"""LLM 请求级 Analytics 查询。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Dict, List, Optional

from .request_record_store import RequestRecordStore, get_request_record_store
from .request_types import (
    LLMRequestRecord,
    LLMSessionRecord,
    LLMTurnRecord,
    RequestStatus,
    calculate_decode_speed,
    calculate_duration_ms,
)


@dataclass(frozen=True)
class RequestAnalyticsSummary:
    """一组请求的聚合结果，未知指标保持 None。"""

    request_count: int = 0
    completed_count: int = 0
    failed_count: int = 0
    cancelled_count: int = 0
    partial_count: int = 0
    tool_call_count: int = 0
    retry_count: int = 0
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    total_cost: Optional[float] = None
    cache_hit_rate: Optional[float] = None
    average_latency_ms: Optional[float] = None
    average_ttft_ms: Optional[float] = None
    decode_speed_tokens_per_second: Optional[float] = None
    by_provider: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        """转换为可用于 UI 和插件的字典。"""
        return {
            "request_count": self.request_count,
            "completed_count": self.completed_count,
            "failed_count": self.failed_count,
            "cancelled_count": self.cancelled_count,
            "partial_count": self.partial_count,
            "tool_call_count": self.tool_call_count,
            "retry_count": self.retry_count,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "total_cost": self.total_cost,
            "cache_hit_rate": self.cache_hit_rate,
            "average_latency_ms": self.average_latency_ms,
            "average_ttft_ms": self.average_ttft_ms,
            "decode_speed_tokens_per_second": self.decode_speed_tokens_per_second,
            "by_provider": dict(self.by_provider),
        }


@dataclass(frozen=True)
class RequestAnalyticsPoint:
    """按 UTC 日期聚合的请求统计点。"""

    day: date
    summary: RequestAnalyticsSummary

    def to_dict(self) -> Dict[str, object]:
        """转换为可用于图表的数据点。"""
        return {"day": self.day.isoformat(), **self.summary.to_dict()}


class LLMAnalytics:
    """围绕 RequestRecordStore 提供只读统计查询。"""

    def __init__(self, store: Optional[RequestRecordStore] = None) -> None:
        self._store = store or get_request_record_store()

    def list_requests(
        self,
        provider_id: Optional[str] = None,
        status: Optional[RequestStatus] = None,
        session_id: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
        descending: bool = True,
    ) -> List[LLMRequestRecord]:
        """分页读取请求记录。"""
        return self._store.list_requests(
            provider_id=provider_id,
            status=status,
            session_id=session_id,
            limit=limit,
            offset=offset,
            descending=descending,
        )

    def get_session(self, session_id: str) -> Optional[LLMSessionRecord]:
        """读取一个 Session 记录。"""
        return self._store.get_session(session_id)

    def list_sessions(self, limit: Optional[int] = None) -> List[LLMSessionRecord]:
        """按更新时间倒序读取 Session。"""
        return self._store.list_sessions(limit=limit)

    def get_turn(self, turn_id: str) -> Optional[LLMTurnRecord]:
        """读取一个 Turn 记录。"""
        return self._store.get_turn(turn_id)

    def list_turns(self, session_id: str) -> List[LLMTurnRecord]:
        """读取 Session 下的 Turn。"""
        return self._store.list_turns(session_id)

    def summarize(
        self,
        provider_id: Optional[str] = None,
        session_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> RequestAnalyticsSummary:
        """聚合请求数量、Usage、缓存和性能指标。"""
        records = self._filtered_records(provider_id, session_id, start_time, end_time)
        return self._summarize(records)

    def daily(self, start_time: datetime, end_time: datetime) -> List[RequestAnalyticsPoint]:
        """按 UTC 日期返回时间序列。"""
        records = self._filtered_records(None, None, start_time, end_time)
        grouped: Dict[date, List[LLMRequestRecord]] = {}
        for record in records:
            grouped.setdefault(_utc(record.started_at).date(), []).append(record)
        return [
            RequestAnalyticsPoint(day, self._summarize(grouped[day]))
            for day in sorted(grouped)
        ]

    def _filtered_records(self, provider_id, session_id, start_time, end_time):
        """读取并按 UTC 时间范围过滤记录。"""
        records = self._store.list_requests(
            provider_id=provider_id, session_id=session_id, limit=None, descending=False
        )
        start = _utc(start_time) if start_time else None
        end = _utc(end_time) if end_time else None
        return [
            record for record in records
            if (start is None or _utc(record.started_at) >= start)
            and (end is None or _utc(record.started_at) <= end)
        ]

    @staticmethod
    def _summarize(records: List[LLMRequestRecord]) -> RequestAnalyticsSummary:
        """计算一组记录的安全聚合值。"""
        counts = _status_counts(records)
        known_input = _known_values(records, "input_total_tokens")
        known_output = _known_values(records, "output_tokens")
        known_total = _known_values(records, "total_tokens")
        known_cost = _known_values(records, "total_cost")
        latencies = _durations(records)
        ttfts = _ttfts(records)
        decode_speeds = _decode_speeds(records)
        cache_read, cache_total = _cache_tokens(records)
        return RequestAnalyticsSummary(
            request_count=len(records),
            completed_count=counts[RequestStatus.COMPLETED],
            failed_count=counts[RequestStatus.FAILED],
            cancelled_count=counts[RequestStatus.CANCELLED],
            partial_count=counts[RequestStatus.PARTIAL],
            tool_call_count=sum(record.tool_call_count for record in records),
            retry_count=sum(record.retry_count for record in records),
            input_tokens=_optional_sum(known_input),
            output_tokens=_optional_sum(known_output),
            total_tokens=_optional_sum(known_total),
            total_cost=_optional_sum(known_cost),
            cache_hit_rate=(cache_read / cache_total if cache_total else None),
            average_latency_ms=_average(latencies),
            average_ttft_ms=_average(ttfts),
            decode_speed_tokens_per_second=_average(decode_speeds),
            by_provider=_provider_counts(records),
        )


def _status_counts(records: List[LLMRequestRecord]) -> Dict[RequestStatus, int]:
    """统计各请求状态。"""
    result = {status: 0 for status in RequestStatus}
    for record in records:
        result[record.status] = result.get(record.status, 0) + 1
    return result


def _known_values(records: List[LLMRequestRecord], field_name: str) -> List[float]:
    """提取指定 Usage 字段的已知值。"""
    values = []
    for record in records:
        usage = record.usage
        value = getattr(usage, field_name, None) if usage else None
        if value is not None:
            values.append(value)
    return values


def _optional_sum(values: List[float]) -> Optional[float]:
    """已知值为空时返回 None。"""
    return sum(values) if values else None


def _durations(records: List[LLMRequestRecord]) -> List[float]:
    """提取有完整起止时间的请求耗时。"""
    return [
        duration for record in records
        if (duration := calculate_duration_ms(record.started_at, record.completed_at)) is not None
    ]


def _ttfts(records: List[LLMRequestRecord]) -> List[float]:
    """提取有首 Token 时间的 TTFT。"""
    return [
        duration for record in records
        if (duration := calculate_duration_ms(record.started_at, record.first_token_at)) is not None
    ]


def _decode_speeds(records: List[LLMRequestRecord]) -> List[float]:
    """提取拥有输出 Token 和完整流式时间的 Decode 速度。"""
    speeds = []
    for record in records:
        usage = record.usage
        duration = calculate_duration_ms(record.first_token_at, record.completed_at)
        speed = calculate_decode_speed(getattr(usage, "output_tokens", None), duration)
        if speed is not None:
            speeds.append(speed)
    return speeds


def _cache_tokens(records: List[LLMRequestRecord]) -> tuple[int, int]:
    """汇总已完整报告的缓存读取和输入总量。"""
    cache_read = 0
    cache_total = 0
    for record in records:
        usage = record.usage
        if not usage or not usage.cache_metrics_available:
            continue
        input_total = usage.derived_input_total()
        if input_total is None or usage.cache_read_tokens is None:
            continue
        cache_read += usage.cache_read_tokens
        cache_total += input_total
    return cache_read, cache_total


def _provider_counts(records: List[LLMRequestRecord]) -> Dict[str, int]:
    """按 Provider 统计请求数。"""
    result: Dict[str, int] = {}
    for record in records:
        result[record.provider_id] = result.get(record.provider_id, 0) + 1
    return result


def _average(values: List[float]) -> Optional[float]:
    """计算平均值，输入为空时保持未知。"""
    return round(sum(values) / len(values), 2) if values else None


def _utc(value: datetime) -> datetime:
    """统一时间为 UTC aware。"""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
