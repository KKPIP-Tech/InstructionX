"""LLM Request Runtime、Session/Turn 和流式收尾测试。"""

import asyncio
import threading
from datetime import datetime, timezone
from types import SimpleNamespace

from core.llm.llm_provider import LLMProvider
from core.llm.provider_interface import ChatResponse, UsageInfo
from core.llm.request_record_store import RequestRecordStore
from core.llm.request_runtime import RequestRuntime
from core.llm.request_types import (
    AttemptStatus,
    LLMOperation,
    RequestConfigSnapshot,
    RequestStatus,
    TurnStatus,
    UsageSource,
)


def _snapshot(pricing=None) -> RequestConfigSnapshot:
    """构造不含凭据的测试配置快照。"""
    return RequestConfigSnapshot(
        provider_id="provider-a",
        protocol="openai-compatible",
        adapter="openai-compatible",
        model_id="model-a",
        base_url="https://example.invalid/v1",
        config_version=1,
        pricing_snapshot=pricing or {},
    )


def test_runtime_persists_session_turn_retry_and_tool_count(tmp_path):
    """重试、工具数量和 Turn 终态必须在同一请求链路中保存。"""
    store = RequestRecordStore(tmp_path, durable=False)
    try:
        runtime = RequestRuntime(store)
        request = runtime.start_request(
            provider_id="provider-a",
            model_id="model-a",
            operation=LLMOperation.CHAT,
            config_snapshot=_snapshot(),
            request_id="request-a",
            session_id="session-a",
            turn_id="turn-a",
        )
        first_attempt = request.start_attempt(remote_request_id="remote-a")
        second_attempt = request.start_attempt(remote_request_id="remote-a")
        request.set_tool_call_count(2)
        request.fail(
            RuntimeError("partial response"),
            partial=True,
            usage=UsageInfo(output_tokens=3),
        )

        restored = store.get_request("request-a")
        attempts = store.get_attempts("request-a")
        session = store.get_session("session-a")
        turn = store.get_turn("turn-a")

        assert restored is not None
        assert restored.status is RequestStatus.PARTIAL
        assert restored.retry_count == 1
        assert restored.tool_call_count == 2
        assert restored.usage is not None and restored.usage.output_tokens == 3
        assert [item.attempt_id for item in attempts] == [first_attempt, second_attempt]
        assert attempts[0].status is AttemptStatus.RETRYING
        assert attempts[1].status is AttemptStatus.FAILED
        assert session is not None and session.request_count == 1
        assert turn is not None
        assert turn.status is TurnStatus.PARTIAL
        assert turn.request_count == 1
        assert turn.tool_call_count == 2
    finally:
        store.close()


def test_runtime_cancel_preserves_partial_usage(tmp_path):
    """取消状态要保留已收到的 Usage 与 Attempt 终态。"""
    store = RequestRecordStore(tmp_path, durable=False)
    try:
        runtime = RequestRuntime(store)
        request = runtime.start_request(
            provider_id="provider-a",
            model_id="model-a",
            operation=LLMOperation.CHAT,
            config_snapshot=_snapshot(),
            request_id="request-cancel",
            session_id="session-cancel",
            turn_id="turn-cancel",
        )
        request.start_attempt()
        request.mark_first_token()
        request.cancel(
            asyncio.CancelledError(),
            usage=UsageInfo(input_tokens=4, output_tokens=2, total_tokens=6),
        )

        restored = store.get_request("request-cancel")
        attempt = store.get_attempts("request-cancel")[0]
        assert restored is not None and restored.status is RequestStatus.CANCELLED
        assert restored.usage is not None
        assert restored.usage.output_tokens == 2
        assert attempt.status is AttemptStatus.CANCELLED
        assert attempt.usage is not None and attempt.usage.total_tokens == 6
    finally:
        store.close()


def test_runtime_pricing_preserves_provider_reported_subcosts(tmp_path):
    """快照只补齐缺失费用，不覆盖 Provider 已报告的单项费用。"""
    store = RequestRecordStore(tmp_path, durable=False)
    try:
        runtime = RequestRuntime(store)
        request = runtime.start_request(
            provider_id="provider-a",
            model_id="model-a",
            operation=LLMOperation.CHAT,
            config_snapshot=_snapshot({
                "input_price_per_1m": 100.0,
                "output_price_per_1m": 100.0,
            }),
            request_id="request-pricing",
        )
        request.start_attempt()
        request.complete(UsageInfo(
            input_tokens=10,
            output_tokens=20,
            total_tokens=30,
            input_cost=0.123,
        ))

        restored = store.get_request("request-pricing")
        assert restored is not None and restored.usage is not None
        assert restored.usage.input_cost == 0.123
        assert restored.usage.output_cost == 0.002
        assert restored.usage.source is UsageSource.RECONSTRUCTED
    finally:
        store.close()


def test_async_stream_close_finalizes_request_and_releases_lease(tmp_path):
    """调用方提前关闭异步流时必须落盘取消状态并释放租约。"""

    async def scenario():
        store = RequestRecordStore(tmp_path, durable=False)
        try:
            runtime = RequestRuntime(store)
            request = runtime.start_request(
                provider_id="provider-a",
                model_id="model-a",
                operation=LLMOperation.CHAT,
                config_snapshot=_snapshot(),
                request_id="request-stream-close",
                session_id="session-stream",
                turn_id="turn-stream",
            )
            request.start_attempt()
            owner = object.__new__(LLMProvider)
            owner._stream_local = threading.local()
            owner._health = {}
            owner._logger = SimpleNamespace(warning=lambda *args: None)

            async def source():
                yield ChatResponse(
                    content="partial",
                    model="model-a",
                    usage=UsageInfo(input_tokens=5, output_tokens=2, total_tokens=7),
                )
                await asyncio.sleep(10)

            wrapped = owner._track_async_stream(
                source(), "provider-a", "model-a", SimpleNamespace(chat_model="model-a"), request
            )
            try:
                chunk = await wrapped.__anext__()
                assert chunk.content == "partial"
            finally:
                await wrapped.aclose()

            restored = store.get_request("request-stream-close")
            assert restored is not None
            assert restored.status is RequestStatus.CANCELLED
            assert restored.usage is not None and restored.usage.output_tokens == 2
            assert owner._stream_local.metrics["interruption"]
        finally:
            store.close()

    asyncio.run(scenario())


def test_provider_replacement_waits_for_active_request(tmp_path):
    """配置替换时旧 Provider 要等进行中请求终态后再关闭。"""
    store = RequestRecordStore(tmp_path, durable=False)
    try:
        closed = threading.Event()

        class Provider:
            """用于验证生命周期租约的 Provider。"""

            provider_type = "fake"
            chat_model = "model-a"
            base_url = "https://example.invalid/v1"
            config = {}

            def close(self):
                closed.set()

        owner = object.__new__(LLMProvider)
        owner._request_runtime = RequestRuntime(store)
        owner._analytics = None
        owner._config = SimpleNamespace(
            version=1,
            get_provider=lambda name: None,
        )
        owner._models_cache = {}
        owner._provider_lifecycle_lock = threading.RLock()
        owner._active_provider_calls = {}
        owner._retired_providers = {}
        provider = Provider()

        request = owner._start_request_runtime(
            "provider-a", provider, "model-a", LLMOperation.CHAT, "request-lease"
        )
        owner._retire_provider(provider)
        assert not closed.is_set()
        request.complete()
        assert closed.wait(1)
    finally:
        store.close()
