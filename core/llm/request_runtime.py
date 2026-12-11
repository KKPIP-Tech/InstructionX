"""LLM 请求级生命周期运行时。"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional
from uuid import uuid4

from .provider_interface import UsageInfo
from .request_record_store import RequestRecordStore, get_request_record_store
from .request_types import (
    AttemptStatus,
    LLMOperation,
    LLMRequestAttempt,
    LLMRequestRecord,
    LLMUsage,
    RequestConfigSnapshot,
    RequestStatus,
    TurnStatus,
    UsageSource,
)


_MAX_ERROR_MESSAGE_LENGTH = 2000
TOKENS_PER_MILLION = 1_000_000
logger = logging.getLogger(__name__)


@dataclass
class RuntimeRequest:
    """一个逻辑 Request 的可变运行时句柄。"""

    runtime: "RequestRuntime"
    record: LLMRequestRecord
    attempts: list[LLMRequestAttempt] = field(default_factory=list)
    active_attempt: Optional[LLMRequestAttempt] = None
    finalizer: Optional[Callable[[], None]] = None
    _finalized: bool = False

    @property
    def request_id(self) -> str:
        """返回逻辑 Request ID。"""
        return self.record.request_id

    @property
    def attempt_id(self) -> Optional[str]:
        """返回当前 Attempt ID。"""
        return self.active_attempt.attempt_id if self.active_attempt else None

    def start_attempt(self, remote_request_id: Optional[str] = None) -> str:
        """开始一次实际发送，并持久化 Attempt。"""
        if self._is_terminal():
            return ""
        self._finish_active_attempt(AttemptStatus.RETRYING)
        attempt = LLMRequestAttempt(
            attempt_id=uuid4().hex,
            request_id=self.request_id,
            attempt_number=len(self.attempts) + 1,
            status=AttemptStatus.RUNNING,
            started_at=self.runtime.now(),
            remote_request_id=remote_request_id,
        )
        self.attempts.append(attempt)
        self.active_attempt = attempt
        self.record.retry_count = max(0, attempt.attempt_number - 1)
        self.runtime.persist_attempt(attempt)
        self.runtime.persist_request(self.record)
        return attempt.attempt_id

    def mark_first_token(self) -> None:
        """记录首次输出时间，只接受第一次有效事件。"""
        if self.record.first_token_at is None:
            self.record.first_token_at = self.runtime.now()
            self.runtime.persist_request(self.record)

    def set_tool_call_count(self, count: int) -> None:
        """记录本次响应声明的工具调用数量。"""
        self.record.tool_call_count = max(0, int(count))
        self.runtime.persist_request(self.record)

    def complete(self, usage: Any = None) -> None:
        """以成功状态完成 Request。"""
        self._finish(RequestStatus.COMPLETED, usage=usage)

    def fail(self, error: BaseException, partial: bool = False, usage: Any = None) -> None:
        """以失败或部分完成状态结束 Request。"""
        status = RequestStatus.PARTIAL if partial else RequestStatus.FAILED
        self._finish(status, error=error, usage=usage)

    def cancel(
        self,
        error: Optional[BaseException] = None,
        usage: Any = None,
    ) -> None:
        """记录取消状态并保留已有部分用量。"""
        self._finish(RequestStatus.CANCELLED, error=error, usage=usage)

    def _finish(
        self,
        status: RequestStatus,
        usage: Any = None,
        error: Optional[BaseException] = None,
    ) -> None:
        """统一完成逻辑并保证 Request 至少落盘一次。"""
        if self._is_terminal():
            return
        normalized = self.runtime.normalize_usage(
            usage, self.record.config_snapshot.pricing_snapshot
        )
        if normalized is not None:
            self.record.usage = normalized
        self.record.status = status
        self.record.completed_at = self.runtime.now()
        if error is not None:
            self.record.error_code = error.__class__.__name__
            self.record.error_message = _error_text(error)
        self._finish_active_attempt(self._attempt_status(status), usage=normalized, error=error)
        self.runtime.persist_request(self.record)
        self.runtime.persist_turn_status(self.record)
        self._run_finalizer()

    def _run_finalizer(self) -> None:
        """幂等释放 Provider 请求租约。"""
        if self._finalized or self.finalizer is None:
            return
        self._finalized = True
        try:
            self.finalizer()
        except Exception as exc:
            logger.error("LLM Provider 请求租约释放失败：%s", exc)

    def _finish_active_attempt(
        self,
        status: AttemptStatus,
        usage: Optional[LLMUsage] = None,
        error: Optional[BaseException] = None,
    ) -> None:
        """更新当前 Attempt 的结束状态。"""
        attempt = self.active_attempt
        if attempt is None or attempt.completed_at is not None:
            return
        attempt.status = status
        attempt.completed_at = self.runtime.now()
        if usage is not None:
            attempt.usage = usage
        if error is not None:
            attempt.error_code = error.__class__.__name__
            attempt.error_message = _error_text(error)
        self.runtime.persist_attempt(attempt)

    @staticmethod
    def _attempt_status(status: RequestStatus) -> AttemptStatus:
        """将逻辑 Request 状态映射为 Attempt 状态。"""
        mapping = {
            RequestStatus.COMPLETED: AttemptStatus.COMPLETED,
            RequestStatus.CANCELLED: AttemptStatus.CANCELLED,
            RequestStatus.PARTIAL: AttemptStatus.FAILED,
            RequestStatus.FAILED: AttemptStatus.FAILED,
        }
        return mapping.get(status, AttemptStatus.FAILED)

    def _is_terminal(self) -> bool:
        """判断 Request 是否已经结束。"""
        return self.record.status in {
            RequestStatus.COMPLETED,
            RequestStatus.FAILED,
            RequestStatus.CANCELLED,
            RequestStatus.PARTIAL,
        }


class RequestRuntime:
    """创建 Request/Attempt 并把每个生命周期状态写入持久层。"""

    def __init__(
        self,
        store: Optional[RequestRecordStore] = None,
        clock=None,
    ) -> None:
        self.store = store or get_request_record_store()
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def now(self) -> datetime:
        """返回 UTC 当前时间或测试注入时间。"""
        value = self._clock()
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def start_request(
        self,
        provider_id: str,
        model_id: str,
        operation: LLMOperation,
        config_snapshot: RequestConfigSnapshot,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        turn_id: Optional[str] = None,
        finalizer: Optional[Callable[[], None]] = None,
    ) -> RuntimeRequest:
        """创建并立即持久化一条运行中的 Request。"""
        record = LLMRequestRecord(
            request_id=request_id or uuid4().hex,
            operation=operation,
            provider_id=provider_id,
            model_id=model_id,
            status=RequestStatus.RUNNING,
            started_at=self.now(),
            config_snapshot=config_snapshot,
            session_id=session_id,
            turn_id=turn_id,
        )
        runtime_request = RuntimeRequest(self, record, finalizer=finalizer)
        self.persist_request_context(session_id, turn_id, record.started_at)
        self.persist_request(record)
        return runtime_request

    def persist_request_context(
        self,
        session_id: Optional[str],
        turn_id: Optional[str],
        started_at: datetime,
    ) -> None:
        """创建或递增 Session/Turn 关联，失败时记录日志。"""
        if not session_id:
            return
        try:
            self.store.ensure_request_context(session_id, turn_id, started_at)
        except Exception as exc:
            logger.error("LLM Session/Turn 关联写入失败（session_id=%s）：%s", session_id, exc)

    def persist_turn_status(self, record: LLMRequestRecord) -> None:
        """把 Request 终态同步到所属 Turn。"""
        if record.completed_at is None:
            return
        if not record.turn_id:
            if record.session_id:
                try:
                    self.store.touch_session(record.session_id, record.completed_at)
                except Exception as exc:
                    logger.error(
                        "LLM Session 状态写入失败（session_id=%s）：%s",
                        record.session_id,
                        exc,
                    )
            return
        status = {
            RequestStatus.COMPLETED: TurnStatus.COMPLETED,
            RequestStatus.CANCELLED: TurnStatus.CANCELLED,
            RequestStatus.PARTIAL: TurnStatus.PARTIAL,
            RequestStatus.FAILED: TurnStatus.FAILED,
        }.get(record.status, TurnStatus.FAILED)
        try:
            self.store.finish_turn(
                record.turn_id,
                status,
                record.completed_at,
                tool_call_count=record.tool_call_count,
            )
        except Exception as exc:
            logger.error("LLM Turn 状态写入失败（turn_id=%s）：%s", record.turn_id, exc)

    def persist_request(self, record: LLMRequestRecord) -> None:
        """持久化 Request，存储失败时记录日志并继续保护主调用。"""
        try:
            self.store.record_request(record)
        except Exception as exc:
            logger.error("LLM 请求记录写入失败（request_id=%s）：%s", record.request_id, exc)

    def persist_attempt(self, attempt: LLMRequestAttempt) -> None:
        """持久化 Attempt，存储失败时记录日志并继续保护主调用。"""
        try:
            self.store.record_attempt(attempt)
        except Exception as exc:
            logger.error("LLM Attempt 记录写入失败（attempt_id=%s）：%s", attempt.attempt_id, exc)

    @staticmethod
    def normalize_usage(
        value: Any,
        pricing_snapshot: Optional[dict] = None,
    ) -> Optional[LLMUsage]:
        """把新旧 Usage 转成统一契约，异常值降级为部分来源。"""
        if value is None:
            return None
        if isinstance(value, LLMUsage):
            try:
                value.validate()
            except ValueError as exc:
                logger.warning("统一 Usage 校验失败，保留为不可用来源：%s", exc)
                return LLMUsage(source=UsageSource.PARTIAL)
            return _apply_snapshot_pricing(value, pricing_snapshot)
        if not isinstance(value, UsageInfo):
            return None
        usage = LLMUsage.from_legacy_usage(value)
        try:
            usage.validate()
        except ValueError as exc:
            logger.warning("旧 Usage 转换失败，保留部分来源：%s", exc)
            return LLMUsage(
                output_tokens=value.output_tokens,
                total_tokens=value.total_tokens,
                source=UsageSource.PARTIAL,
            )
        return _apply_snapshot_pricing(usage, pricing_snapshot)


def _error_text(error: BaseException) -> str:
    """截断异常文本，避免错误响应无限膨胀。"""
    message = str(error) or error.__class__.__name__
    return message[:_MAX_ERROR_MESSAGE_LENGTH]


def _apply_snapshot_pricing(usage: LLMUsage, pricing_snapshot: Optional[dict]) -> LLMUsage:
    """使用请求开始时的定价快照补齐可可靠计算的费用。"""
    if not pricing_snapshot or usage.total_cost is not None:
        return usage
    input_price = pricing_snapshot.get("input_price_per_1m")
    output_price = pricing_snapshot.get("output_price_per_1m")
    input_tokens = usage.derived_input_total()
    input_cost = usage.input_cost
    output_cost = usage.output_cost
    if input_cost is None:
        input_cost = _token_cost(input_tokens, input_price)
    if output_cost is None:
        output_cost = _token_cost(usage.output_tokens, output_price)
    total_cost = _sum_known(input_cost, output_cost)
    if input_cost is None and output_cost is None:
        return usage
    return LLMUsage(
        uncached_input_tokens=usage.uncached_input_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        output_tokens=usage.output_tokens,
        reasoning_tokens=usage.reasoning_tokens,
        input_total_tokens=usage.input_total_tokens,
        total_tokens=usage.total_tokens,
        source=UsageSource.RECONSTRUCTED,
        cache_metrics_available=usage.cache_metrics_available,
        input_cost=input_cost,
        output_cost=output_cost,
        total_cost=total_cost,
    )


def _token_cost(tokens: Optional[int], price: Any) -> Optional[float]:
    """按每百万 Token 定价计算费用。"""
    if tokens is None or price is None:
        return None
    try:
        numeric_price = float(price)
    except (TypeError, ValueError):
        logger.warning("请求定价快照包含不可解析的价格：%r", price)
        return None
    if numeric_price < 0:
        logger.warning("请求定价快照包含负价格：%r", price)
        return None
    return round(tokens * numeric_price / TOKENS_PER_MILLION, 8)


def _sum_known(first: Optional[float], second: Optional[float]) -> Optional[float]:
    """只在至少一个分项已知时计算费用总和。"""
    if first is None and second is None:
        return None
    return round((first or 0.0) + (second or 0.0), 8)

