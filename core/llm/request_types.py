"""LLM 请求、尝试和统一用量的数据契约。

本模块是 LLM 运行时升级的兼容基础。旧的 ``UsageInfo``、``UsageRecord``
和 ``Conversation`` 继续服务既有插件，本模块描述新的请求级内部契约，
用于区分 Session、Turn、逻辑 Request 和实际 Attempt。

设计约束：
    - ``None`` 表示未知或 Provider 未报告，``0`` 表示明确为零；
    - Reasoning Token 属于 Output Token 的子集；
    - 缓存拆分只有在语义完整时才计算；
    - 请求记录保存状态和配置快照，不能依赖当前配置重算历史。
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional


MILLISECONDS_PER_SECOND = 1000.0


class UsageSource(str, Enum):
    """Usage 数值的来源。"""

    PROVIDER_REPORTED = "provider_reported"
    RECONSTRUCTED = "reconstructed"
    TOKENIZER_ESTIMATED = "tokenizer_estimated"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"
    LEGACY = "legacy"


class RequestStatus(str, Enum):
    """逻辑 LLM Request 的生命周期状态。"""

    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PARTIAL = "partial"


class AttemptStatus(str, Enum):
    """一次实际网络发送 Attempt 的状态。"""

    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRYING = "retrying"


class LLMOperation(str, Enum):
    """请求执行的能力类型。"""

    CHAT = "chat"
    EMBEDDING = "embedding"
    IMAGE = "image"
    TEXT_TO_SPEECH = "text_to_speech"


class SessionStatus(str, Enum):
    """LLM Session 生命周期状态。"""

    ACTIVE = "active"
    ARCHIVED = "archived"


class TurnStatus(str, Enum):
    """一次用户交互 Turn 的生命周期状态。"""

    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PARTIAL = "partial"


@dataclass(frozen=True, slots=True)
class LLMUsage:
    """一次 LLM 请求的规范化 Token 和费用数据。

    ``None`` 与零具有不同语义。Provider 没有报告某项数据时必须保留
    ``None``，调用方可以据此显示 ``N/A``，避免把未知数据伪装成零。
    """

    uncached_input_tokens: Optional[int] = None
    cache_read_tokens: Optional[int] = None
    cache_write_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    input_total_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    source: UsageSource = UsageSource.UNAVAILABLE
    cache_metrics_available: bool = False
    input_cost: Optional[float] = None
    output_cost: Optional[float] = None
    total_cost: Optional[float] = None

    def derived_input_total(self) -> Optional[int]:
        """在三类输入 Token 都已知时计算输入总量。"""
        values = (
            self.uncached_input_tokens,
            self.cache_read_tokens,
            self.cache_write_tokens,
        )
        if any(value is None for value in values):
            return self.input_total_tokens
        return sum(values)

    def derived_total(self) -> Optional[int]:
        """在输入总量和输出 Token 都已知时计算总量。"""
        input_total = self.derived_input_total()
        if input_total is None or self.output_tokens is None:
            return self.total_tokens
        return input_total + self.output_tokens

    def cache_hit_rate(self) -> Optional[float]:
        """计算 Token 级缓存命中率，数据不足时返回 ``None``。"""
        if not self.cache_metrics_available:
            return None
        values = (
            self.uncached_input_tokens,
            self.cache_read_tokens,
            self.cache_write_tokens,
        )
        if any(value is None for value in values):
            return None
        denominator = sum(values)
        if denominator == 0:
            return None
        return self.cache_read_tokens / denominator

    def validate(self) -> None:
        """验证 Token 分项之间的基本不变量。"""
        token_fields = (
            self.uncached_input_tokens,
            self.cache_read_tokens,
            self.cache_write_tokens,
            self.output_tokens,
            self.reasoning_tokens,
            self.input_total_tokens,
            self.total_tokens,
        )
        if any(value is not None and value < 0 for value in token_fields):
            raise ValueError("Usage Token 数量不能为负数")
        if (self.reasoning_tokens is not None
                and self.output_tokens is not None
                and self.reasoning_tokens > self.output_tokens):
            raise ValueError("Reasoning Token 不能超过 Output Token")
        self._validate_totals()

    def _validate_totals(self) -> None:
        """验证已知总量与可推导分项的一致性。"""
        derived_input = self._known_input_sum()
        if (derived_input is not None
                and self.input_total_tokens is not None
                and derived_input != self.input_total_tokens):
            raise ValueError("输入 Token 分项与输入总量不一致")
        if (self.total_tokens is not None
                and self.output_tokens is not None
                and derived_input is not None
                and self.total_tokens != derived_input + self.output_tokens):
            raise ValueError("输入和输出 Token 与总量不一致")

    def _known_input_sum(self) -> Optional[int]:
        """返回三类输入 Token 的和，缺少任一项时返回 ``None``。"""
        values = (
            self.uncached_input_tokens,
            self.cache_read_tokens,
            self.cache_write_tokens,
        )
        if any(value is None for value in values):
            return None
        return sum(values)

    def to_dict(self) -> Dict[str, Any]:
        """转换为可持久化字典。"""
        return {
            "uncached_input_tokens": self.uncached_input_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "input_total_tokens": self.input_total_tokens,
            "total_tokens": self.total_tokens,
            "source": self.source.value,
            "cache_metrics_available": self.cache_metrics_available,
            "input_cost": self.input_cost,
            "output_cost": self.output_cost,
            "total_cost": self.total_cost,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMUsage":
        """从持久化字典创建 Usage，未知字段会被忽略。"""
        source = _enum_value(UsageSource, data.get("source"), UsageSource.UNAVAILABLE)
        usage = cls(
            uncached_input_tokens=data.get("uncached_input_tokens"),
            cache_read_tokens=data.get("cache_read_tokens"),
            cache_write_tokens=data.get("cache_write_tokens"),
            output_tokens=data.get("output_tokens"),
            reasoning_tokens=data.get("reasoning_tokens"),
            input_total_tokens=data.get("input_total_tokens"),
            total_tokens=data.get("total_tokens"),
            source=source,
            cache_metrics_available=bool(data.get("cache_metrics_available", False)),
            input_cost=data.get("input_cost"),
            output_cost=data.get("output_cost"),
            total_cost=data.get("total_cost"),
        )
        usage.validate()
        return usage

    @classmethod
    def from_legacy_usage(cls, usage: Any) -> "LLMUsage":
        """把旧 ``UsageInfo`` 转换为可追溯的 Legacy Usage。

        旧字段只有在缓存读取和写入都明确时才可以拆分输入 Token，
        因此旧 ``input_tokens`` 默认保留为输入总量。
        """
        cache_read = getattr(usage, "cache_read_tokens", None)
        cache_write = getattr(usage, "cache_creation_tokens", None)
        cache_available = getattr(usage, "cache_metrics_available", None)
        if cache_available is None:
            cache_available = cache_read is not None and cache_write is not None
        uncached = None
        input_total = getattr(usage, "input_tokens", None)
        if cache_available and input_total is not None:
            uncached = input_total - cache_read - cache_write
            if uncached < 0:
                uncached = None
                cache_available = False
        source = _enum_value(
            UsageSource,
            getattr(usage, "source", None),
            UsageSource.LEGACY,
        )
        return cls(
            uncached_input_tokens=uncached,
            cache_read_tokens=cache_read,
            cache_write_tokens=cache_write,
            output_tokens=getattr(usage, "output_tokens", None),
            reasoning_tokens=getattr(usage, "reasoning_tokens", None),
            input_total_tokens=input_total,
            total_tokens=getattr(usage, "total_tokens", None),
            source=source,
            cache_metrics_available=cache_available,
            input_cost=getattr(usage, "input_cost", None),
            output_cost=getattr(usage, "output_cost", None),
            total_cost=getattr(usage, "total_cost", None),
        )


@dataclass
class LLMSessionRecord:
    """请求级 Session 的最小持久化记录。"""

    session_id: str
    started_at: datetime
    updated_at: datetime
    status: SessionStatus = SessionStatus.ACTIVE
    title: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    request_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """转换为可持久化字典。"""
        return {
            "session_id": self.session_id,
            "started_at": self.started_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "status": self.status.value,
            "title": self.title,
            "metadata": deepcopy(self.metadata),
            "request_count": self.request_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMSessionRecord":
        """从持久化字典创建 Session 记录。"""
        return cls(
            session_id=str(data.get("session_id", "")),
            started_at=_parse_datetime(data.get("started_at")),
            updated_at=_parse_datetime(data.get("updated_at")),
            status=_enum_value(SessionStatus, data.get("status"), SessionStatus.ACTIVE),
            title=data.get("title"),
            metadata=deepcopy(data.get("metadata", {})),
            request_count=int(data.get("request_count", 0)),
        )


@dataclass
class LLMTurnRecord:
    """一次用户交互 Turn 的最小持久化记录。"""

    turn_id: str
    session_id: str
    started_at: datetime
    status: TurnStatus = TurnStatus.CREATED
    completed_at: Optional[datetime] = None
    request_count: int = 0
    tool_call_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """转换为可持久化字典。"""
        return {
            "turn_id": self.turn_id,
            "session_id": self.session_id,
            "started_at": self.started_at.isoformat(),
            "status": self.status.value,
            "completed_at": _datetime_value(self.completed_at),
            "request_count": self.request_count,
            "tool_call_count": self.tool_call_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMTurnRecord":
        """从持久化字典创建 Turn 记录。"""
        return cls(
            turn_id=str(data.get("turn_id", "")),
            session_id=str(data.get("session_id", "")),
            started_at=_parse_datetime(data.get("started_at")),
            status=_enum_value(TurnStatus, data.get("status"), TurnStatus.CREATED),
            completed_at=_optional_datetime(data.get("completed_at")),
            request_count=int(data.get("request_count", 0)),
            tool_call_count=int(data.get("tool_call_count", 0)),
        )


@dataclass(frozen=True, slots=True)
class RequestConfigSnapshot:
    """请求开始时捕获的 Provider、Model 和定价配置。"""

    provider_id: str
    protocol: str
    adapter: str
    model_id: str
    base_url: str
    config_version: int
    credential_ref: Optional[str] = None
    model_snapshot: Dict[str, Any] = field(default_factory=dict)
    pricing_snapshot: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """转换为深拷贝字典，防止调用方修改快照。"""
        return {
            "provider_id": self.provider_id,
            "protocol": self.protocol,
            "adapter": self.adapter,
            "model_id": self.model_id,
            "base_url": self.base_url,
            "config_version": self.config_version,
            "credential_ref": self.credential_ref,
            "model_snapshot": deepcopy(self.model_snapshot),
            "pricing_snapshot": deepcopy(self.pricing_snapshot),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RequestConfigSnapshot":
        """从持久化字典创建配置快照。"""
        return cls(
            provider_id=str(data.get("provider_id", "")),
            protocol=str(data.get("protocol", "")),
            adapter=str(data.get("adapter", "")),
            model_id=str(data.get("model_id", "")),
            base_url=str(data.get("base_url", "")),
            config_version=int(data.get("config_version", 0)),
            credential_ref=data.get("credential_ref"),
            model_snapshot=deepcopy(data.get("model_snapshot", {})),
            pricing_snapshot=deepcopy(data.get("pricing_snapshot", {})),
        )


@dataclass
class LLMRequestRecord:
    """一次逻辑 LLM Request 的生命周期记录。"""

    request_id: str
    operation: LLMOperation
    provider_id: str
    model_id: str
    status: RequestStatus
    started_at: datetime
    config_snapshot: RequestConfigSnapshot
    session_id: Optional[str] = None
    turn_id: Optional[str] = None
    first_token_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    usage: Optional[LLMUsage] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    tool_call_count: int = 0
    retry_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """转换为可持久化字典。"""
        return {
            "request_id": self.request_id,
            "operation": self.operation.value,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "status": self.status.value,
            "started_at": self.started_at.isoformat(),
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "first_token_at": _datetime_value(self.first_token_at),
            "completed_at": _datetime_value(self.completed_at),
            "usage": self.usage.to_dict() if self.usage else None,
            "config_snapshot": self.config_snapshot.to_dict(),
            "error_code": self.error_code,
            "error_message": self.error_message,
            "tool_call_count": self.tool_call_count,
            "retry_count": self.retry_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMRequestRecord":
        """从持久化字典创建 Request 记录。"""
        usage_data = data.get("usage")
        return cls(
            request_id=str(data.get("request_id", "")),
            operation=_enum_value(LLMOperation, data.get("operation"), LLMOperation.CHAT),
            provider_id=str(data.get("provider_id", "")),
            model_id=str(data.get("model_id", "")),
            status=_enum_value(RequestStatus, data.get("status"), RequestStatus.CREATED),
            started_at=_parse_datetime(data.get("started_at")),
            config_snapshot=RequestConfigSnapshot.from_dict(
                data.get("config_snapshot", {})
            ),
            session_id=data.get("session_id"),
            turn_id=data.get("turn_id"),
            first_token_at=_optional_datetime(data.get("first_token_at")),
            completed_at=_optional_datetime(data.get("completed_at")),
            usage=LLMUsage.from_dict(usage_data) if usage_data else None,
            error_code=data.get("error_code"),
            error_message=data.get("error_message"),
            tool_call_count=int(data.get("tool_call_count", 0)),
            retry_count=int(data.get("retry_count", 0)),
        )


@dataclass
class LLMRequestAttempt:
    """一次逻辑 Request 中的实际网络发送尝试。"""

    attempt_id: str
    request_id: str
    attempt_number: int
    status: AttemptStatus
    started_at: datetime
    completed_at: Optional[datetime] = None
    remote_request_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    usage: Optional[LLMUsage] = None

    def to_dict(self) -> Dict[str, Any]:
        """转换为可持久化字典。"""
        return {
            "attempt_id": self.attempt_id,
            "request_id": self.request_id,
            "attempt_number": self.attempt_number,
            "status": self.status.value,
            "started_at": self.started_at.isoformat(),
            "completed_at": _datetime_value(self.completed_at),
            "remote_request_id": self.remote_request_id,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "usage": self.usage.to_dict() if self.usage else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMRequestAttempt":
        """从持久化字典创建 Attempt 记录。"""
        usage_data = data.get("usage")
        return cls(
            attempt_id=str(data.get("attempt_id", "")),
            request_id=str(data.get("request_id", "")),
            attempt_number=int(data.get("attempt_number", 0)),
            status=_enum_value(AttemptStatus, data.get("status"), AttemptStatus.CREATED),
            started_at=_parse_datetime(data.get("started_at")),
            completed_at=_optional_datetime(data.get("completed_at")),
            remote_request_id=data.get("remote_request_id"),
            error_code=data.get("error_code"),
            error_message=data.get("error_message"),
            usage=LLMUsage.from_dict(usage_data) if usage_data else None,
        )


def calculate_duration_ms(
    started_at: Optional[datetime],
    completed_at: Optional[datetime],
) -> Optional[float]:
    """计算两个时间点之间的毫秒数，数据不足或顺序错误时返回 ``None``。"""
    if started_at is None or completed_at is None:
        return None
    seconds = (completed_at - started_at).total_seconds()
    if seconds < 0:
        return None
    return round(seconds * MILLISECONDS_PER_SECOND, 2)


def calculate_decode_speed(
    output_tokens: Optional[int],
    decode_duration_ms: Optional[float],
) -> Optional[float]:
    """计算 Decode Tok/s，数据不足或耗时为零时返回 ``None``。"""
    if output_tokens is None or not decode_duration_ms or decode_duration_ms <= 0:
        return None
    return round(output_tokens / (decode_duration_ms / MILLISECONDS_PER_SECOND), 2)


def _enum_value(enum_type, value: Any, default):
    """安全解析枚举值，兼容未知的历史值。"""
    try:
        return enum_type(value)
    except (TypeError, ValueError):
        return default


def _parse_datetime(value: Any) -> datetime:
    """解析时间并统一为带 UTC 时区的 datetime。"""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value)
    else:
        parsed = datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _optional_datetime(value: Any) -> Optional[datetime]:
    """解析可选时间值。"""
    if value is None:
        return None
    return _parse_datetime(value)


def _datetime_value(value: Optional[datetime]) -> Optional[str]:
    """把可选时间转换为 ISO 字符串。"""
    return value.isoformat() if value is not None else None
