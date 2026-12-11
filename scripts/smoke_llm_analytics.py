"""LLM Session、Turn、Usage 和 Analytics 无网冒烟验证。"""

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from core.llm.analytics import LLMAnalytics
from core.llm.provider_interface import UsageInfo
from core.llm.request_record_store import RequestRecordStore
from core.llm.request_runtime import RequestRuntime
from core.llm.request_types import (
    LLMOperation,
    RequestConfigSnapshot,
    RequestStatus,
    UsageSource,
)


def main() -> None:
    """执行 Session/Turn 持久化和 Analytics 验证。"""
    with TemporaryDirectory() as root:
        store = RequestRecordStore(Path(root), durable=False)
        runtime = RequestRuntime(store)
        request = runtime.start_request(
            provider_id="provider-a",
            model_id="model-a",
            operation=LLMOperation.CHAT,
            config_snapshot=RequestConfigSnapshot(
                provider_id="provider-a",
                protocol="openai-compatible",
                adapter="openai-compatible",
                model_id="model-a",
                base_url="https://example.invalid/v1",
                config_version=3,
                pricing_snapshot={
                    "input_price_per_1m": 2.0,
                    "output_price_per_1m": 4.0,
                },
            ),
            request_id="request-a",
            session_id="session-a",
            turn_id="turn-a",
        )
        request.start_attempt()
        request.mark_first_token()
        request.set_tool_call_count(2)
        request.complete(UsageInfo(input_tokens=100, output_tokens=50, total_tokens=150))

        restored = store.get_request("request-a")
        session = store.get_session("session-a")
        turn = store.get_turn("turn-a")
        summary = LLMAnalytics(store).summarize()
        assert restored is not None and restored.status is RequestStatus.COMPLETED
        assert restored.usage is not None
        assert restored.usage.source is UsageSource.RECONSTRUCTED
        assert restored.usage.total_cost == 0.0004
        assert session is not None and session.request_count == 1
        assert turn is not None and turn.status.value == "completed"
        assert turn.tool_call_count == 2
        assert summary.request_count == 1
        assert summary.output_tokens == 50
        assert summary.tool_call_count == 2
        assert summary.average_ttft_ms is not None
        store.flush()
        store.close()
    print("LLM session analytics smoke: PASS")


if __name__ == "__main__":
    main()
