"""LLM 请求级契约测试。"""

from datetime import datetime, timedelta, timezone

import pytest

from core.llm.provider_interface import UsageInfo
from core.llm.request_types import (
    AttemptStatus,
    LLMOperation,
    LLMRequestAttempt,
    LLMRequestRecord,
    LLMUsage,
    RequestConfigSnapshot,
    RequestStatus,
    UsageSource,
    calculate_decode_speed,
    calculate_duration_ms,
)


def test_usage_preserves_unknown_values_and_explicit_zero() -> None:
    """未知值保留 None，明确零值不能被转换为未知。"""
    usage = LLMUsage(
        uncached_input_tokens=0,
        cache_read_tokens=20,
        cache_write_tokens=0,
        output_tokens=5,
        input_total_tokens=20,
        total_tokens=25,
        source=UsageSource.PROVIDER_REPORTED,
        cache_metrics_available=True,
    )

    usage.validate()

    assert usage.uncached_input_tokens == 0
    assert usage.cache_hit_rate() == 1.0
    assert LLMUsage(output_tokens=None).cache_hit_rate() is None


def test_usage_rejects_inconsistent_totals() -> None:
    """总量和分项矛盾时必须拒绝记录。"""
    usage = LLMUsage(
        uncached_input_tokens=2,
        cache_read_tokens=0,
        cache_write_tokens=0,
        output_tokens=3,
        input_total_tokens=1,
        total_tokens=4,
    )

    with pytest.raises(ValueError, match="输入 Token"):
        usage.validate()


def test_legacy_usage_does_not_invent_uncached_tokens() -> None:
    """旧 UsageInfo 缺少缓存写入数据时保留输入总量，不伪造缓存拆分。"""
    usage = LLMUsage.from_legacy_usage(
        UsageInfo(input_tokens=10, output_tokens=4, total_tokens=14, cache_read_tokens=3)
    )

    assert usage.source is UsageSource.LEGACY
    assert usage.input_total_tokens == 10
    assert usage.uncached_input_tokens is None
    assert usage.cache_metrics_available is False


def test_legacy_usage_splits_complete_cache_metrics() -> None:
    """旧 UsageInfo 的缓存读写均明确时才计算未缓存输入。"""
    usage = LLMUsage.from_legacy_usage(
        UsageInfo(
            input_tokens=10,
            output_tokens=4,
            total_tokens=14,
            cache_read_tokens=3,
            cache_creation_tokens=2,
        )
    )

    usage.validate()

    assert usage.uncached_input_tokens == 5
    assert usage.cache_metrics_available is True


def test_request_and_attempt_roundtrip() -> None:
    """请求、尝试和配置快照序列化后保持关联关系。"""
    started = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)
    snapshot = RequestConfigSnapshot(
        provider_id="openai-main",
        protocol="openai-compatible",
        adapter="openai-compatible",
        model_id="model-a",
        base_url="https://example.invalid/v1",
        config_version=7,
        credential_ref="keychain:v1:abc",
        model_snapshot={"input_price_per_1m": 1.2},
    )
    usage = LLMUsage(output_tokens=2, source=UsageSource.PARTIAL)
    request = LLMRequestRecord(
        request_id="request-1",
        operation=LLMOperation.CHAT,
        provider_id="openai-main",
        model_id="model-a",
        status=RequestStatus.PARTIAL,
        started_at=started,
        config_snapshot=snapshot,
        session_id="session-1",
        turn_id="turn-1",
        usage=usage,
        retry_count=1,
    )
    attempt = LLMRequestAttempt(
        attempt_id="attempt-1",
        request_id=request.request_id,
        attempt_number=2,
        status=AttemptStatus.FAILED,
        started_at=started + timedelta(seconds=1),
        completed_at=started + timedelta(seconds=2),
        error_code="timeout",
    )

    restored_request = LLMRequestRecord.from_dict(request.to_dict())
    restored_attempt = LLMRequestAttempt.from_dict(attempt.to_dict())

    assert restored_request.request_id == "request-1"
    assert restored_request.config_snapshot.model_id == "model-a"
    assert restored_request.usage == usage
    assert restored_request.retry_count == 1
    assert restored_attempt.request_id == restored_request.request_id
    assert restored_attempt.attempt_number == 2
    assert restored_attempt.status is AttemptStatus.FAILED


def test_metrics_return_unknown_when_data_is_insufficient() -> None:
    """性能指标数据不足或非法时返回 None。"""
    started = datetime(2026, 12, 10, tzinfo=timezone.utc)
    completed = started + timedelta(seconds=1.234)

    assert calculate_duration_ms(started, completed) == 1234.0
    assert calculate_duration_ms(completed, started) is None
    assert calculate_decode_speed(20, 2000) == 10.0
    assert calculate_decode_speed(None, 2000) is None
    assert calculate_decode_speed(20, 0) is None
