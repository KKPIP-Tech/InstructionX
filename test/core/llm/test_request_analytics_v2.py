"""LLM 请求级 Analytics 查询测试。"""

from datetime import datetime, timedelta, timezone

from core.llm.analytics import LLMAnalytics
from core.llm.request_record_store import RequestRecordStore
from core.llm.request_types import (
    LLMOperation,
    LLMRequestRecord,
    LLMUsage,
    RequestConfigSnapshot,
    RequestStatus,
    UsageSource,
)


def _record(request_id, started_at, usage, status=RequestStatus.COMPLETED, provider="provider-a"):
    """构造请求级统计记录。"""
    return LLMRequestRecord(
        request_id=request_id,
        operation=LLMOperation.CHAT,
        provider_id=provider,
        model_id="model-a",
        status=status,
        started_at=started_at,
        completed_at=started_at + timedelta(seconds=2),
        first_token_at=started_at + timedelta(seconds=1),
        config_snapshot=RequestConfigSnapshot(
            provider_id=provider,
            protocol="openai-compatible",
            adapter="openai-compatible",
            model_id="model-a",
            base_url="https://example.invalid/v1",
            config_version=1,
        ),
        usage=usage,
    )


def test_analytics_preserves_unknown_zero_and_cache_semantics(tmp_path):
    """Analytics 不得把未知 Usage 当成零，缓存只统计完整语义。"""
    store = RequestRecordStore(tmp_path, durable=False)
    try:
        started = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
        store.record_request(_record(
            "known",
            started,
            LLMUsage(
                uncached_input_tokens=0,
                cache_read_tokens=10,
                cache_write_tokens=0,
                input_total_tokens=10,
                output_tokens=5,
                total_tokens=15,
                source=UsageSource.PROVIDER_REPORTED,
                cache_metrics_available=True,
                total_cost=0.25,
            ),
        ))
        unknown = _record(
            "unknown",
            started + timedelta(minutes=1),
            LLMUsage(output_tokens=3, source=UsageSource.UNAVAILABLE),
            provider="provider-b",
        )
        unknown.retry_count = 2
        unknown.tool_call_count = 1
        store.record_request(unknown)

        summary = LLMAnalytics(store).summarize()
        assert summary.request_count == 2
        assert summary.input_tokens == 10
        assert summary.output_tokens == 8
        assert summary.total_tokens == 15
        assert summary.total_cost == 0.25
        assert summary.cache_hit_rate == 1.0
        assert summary.tool_call_count == 1
        assert summary.retry_count == 2
        assert summary.by_provider == {"provider-a": 1, "provider-b": 1}
    finally:
        store.close()


def test_analytics_daily_and_context_queries_are_utc_ordered(tmp_path):
    """日聚合按 UTC 日期分组，并暴露 Session/Turn 只读查询。"""
    store = RequestRecordStore(tmp_path, durable=False)
    try:
        first = datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc)
        second = datetime(2026, 12, 12, 0, 30, tzinfo=timezone.utc)
        store.record_request(_record("first", first, LLMUsage(output_tokens=1)))
        store.record_request(_record("second", second, LLMUsage(output_tokens=2)))
        store.ensure_request_context("session-a", "turn-a", first)
        store.finish_turn("turn-a", RequestStatus.COMPLETED, first + timedelta(seconds=1))

        analytics = LLMAnalytics(store)
        points = analytics.daily(first - timedelta(minutes=1), second + timedelta(minutes=1))
        assert [point.day.isoformat() for point in points] == ["2026-12-11", "2026-12-12"]
        assert points[0].summary.output_tokens == 1
        assert points[1].summary.output_tokens == 2
        assert analytics.get_session("session-a") is not None
        assert [turn.turn_id for turn in analytics.list_turns("session-a")] == ["turn-a"]
    finally:
        store.close()
