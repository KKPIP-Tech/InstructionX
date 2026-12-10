"""LLM 请求级数据契约的无网络冒烟验证。

运行方式：
    .venv\\Scripts\\python.exe scripts\\smoke_llm_request_contract.py
"""

from datetime import datetime, timedelta, timezone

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


def _complete_usage() -> LLMUsage:
    """构造一条完整的 Provider Usage。"""
    return LLMUsage(
        uncached_input_tokens=100,
        cache_read_tokens=50,
        cache_write_tokens=10,
        output_tokens=20,
        reasoning_tokens=5,
        input_total_tokens=160,
        total_tokens=180,
        source=UsageSource.PROVIDER_REPORTED,
        cache_metrics_available=True,
    )


def _check_usage_invariants() -> None:
    """验证 Token 分项和缓存命中率。"""
    usage = _complete_usage()
    usage.validate()
    assert usage.derived_input_total() == 160
    assert usage.derived_total() == 180
    assert usage.cache_hit_rate() == 50 / 160


def _check_unknown_cache() -> None:
    """验证缓存字段未知时不伪造零或命中率。"""
    usage = LLMUsage(
        input_total_tokens=100,
        output_tokens=20,
        total_tokens=120,
        source=UsageSource.UNAVAILABLE,
    )
    assert usage.cache_hit_rate() is None


def _check_legacy_conversion() -> None:
    """验证旧 Usage 不会被错误解释为未缓存输入。"""
    legacy = UsageInfo(input_tokens=100, output_tokens=20, total_tokens=120)
    converted = LLMUsage.from_legacy_usage(legacy)
    assert converted.input_total_tokens == 100
    assert converted.uncached_input_tokens is None
    assert converted.source is UsageSource.LEGACY


def _check_metrics() -> None:
    """验证耗时和 Decode 速度的纯函数计算。"""
    started = datetime(2026, 1, 1, tzinfo=timezone.utc)
    completed = started + timedelta(seconds=2)
    assert calculate_duration_ms(started, completed) == 2000.0
    assert calculate_decode_speed(20, 2000.0) == 10.0
    assert calculate_decode_speed(None, 2000.0) is None


def _check_record_round_trip() -> None:
    """验证 Request 和 Attempt 的序列化往返。"""
    started = datetime.now(timezone.utc)
    snapshot = RequestConfigSnapshot(
        provider_id="provider-a",
        protocol="openai-chat-completions",
        adapter="openai-compatible",
        model_id="model-a",
        base_url="https://example.invalid/v1",
        config_version=3,
        credential_ref="credential:test",
        model_snapshot={"context_length": 128000},
        pricing_snapshot={"input": 1.0, "output": 2.0},
    )
    record = LLMRequestRecord(
        request_id="request-1",
        operation=LLMOperation.CHAT,
        provider_id="provider-a",
        model_id="model-a",
        status=RequestStatus.COMPLETED,
        started_at=started,
        config_snapshot=snapshot,
        session_id="session-1",
        turn_id="turn-1",
        usage=_complete_usage(),
        retry_count=1,
    )
    restored = LLMRequestRecord.from_dict(record.to_dict())
    assert restored.request_id == record.request_id
    assert restored.config_snapshot.config_version == 3
    assert restored.usage is not None
    assert restored.usage.total_tokens == 180

    attempt = LLMRequestAttempt(
        attempt_id="attempt-1",
        request_id=record.request_id,
        attempt_number=1,
        status=AttemptStatus.COMPLETED,
        started_at=started,
        usage=_complete_usage(),
    )
    restored_attempt = LLMRequestAttempt.from_dict(attempt.to_dict())
    assert restored_attempt.request_id == record.request_id
    assert restored_attempt.status is AttemptStatus.COMPLETED


def main() -> None:
    """执行全部契约检查。"""
    _check_usage_invariants()
    _check_unknown_cache()
    _check_legacy_conversion()
    _check_metrics()
    _check_record_round_trip()
    print("LLM request contract smoke: PASS")


if __name__ == "__main__":
    main()
