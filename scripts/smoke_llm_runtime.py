"""LLM 请求 Runtime 无网冒烟验证。"""

import asyncio
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from core.llm.config import ProviderConfig
from core.llm.llm_provider import LLMProvider
from core.llm.provider_interface import ChatResponse, UsageInfo
from core.llm.request_record_store import RequestRecordStore
from core.llm.request_runtime import RequestRuntime
from core.llm.request_types import RequestStatus


class _Logger:
    """为无网冒烟提供最小日志替身。"""

    def warning(self, *args):
        return None

    def info(self, *args):
        return None

    def error(self, *args):
        return None


class _Provider:
    """模拟同步、异步和流式 Provider。"""

    provider_type = "fake"
    chat_model = "model-a"
    base_url = "https://fake.invalid"

    def chat(self, messages, **kwargs):
        assert kwargs.get("request_id")
        return ChatResponse(
            "ok", "model-a", usage=UsageInfo(input_tokens=2, output_tokens=1, total_tokens=3)
        )

    def stream_chat(self, messages, **kwargs):
        yield ChatResponse("partial", "model-a")
        raise RuntimeError("stream interrupted")

    async def async_chat(self, messages, **kwargs):
        return self.chat(messages, **kwargs)

    async def async_stream_chat(self, messages, **kwargs):
        yield ChatResponse("partial", "model-a")
        raise RuntimeError("async stream interrupted")

    def embed(self, texts, **kwargs):
        return []

    async def async_embed(self, texts, **kwargs):
        return []

    def close(self):
        return None


class _Config:
    """提供可复制的最小 Provider 配置。"""

    version = 0

    def get_provider(self, name):
        return ProviderConfig(
            name=name,
            adapter="fake",
            base_url="https://fake.invalid",
            chat_model="model-a",
        )


def _build_provider(store: RequestRecordStore) -> LLMProvider:
    """构造不触发真实配置加载和网络请求的 LLMProvider。"""
    provider = object.__new__(LLMProvider)
    provider._config = _Config()
    provider._loaded_config_version = 0
    provider._providers = {"fake": _Provider()}
    provider._models_cache = {}
    provider._health = {}
    provider._default_chat_provider = None
    provider._default_embedding_provider = None
    provider._logger = _Logger()
    provider._usage_store = SimpleNamespace(record=lambda record: None)
    provider._request_runtime = RequestRuntime(store)
    provider._stream_local = threading.local()
    return provider


async def _assert_async_stream_interruption(provider: LLMProvider) -> None:
    """验证异步流中断会保留部分 Request。"""
    stream = await provider.async_stream_chat([], provider="fake")
    try:
        async for _ in stream:
            pass
    except RuntimeError:
        return
    raise AssertionError("异步流应当抛出中断异常")


def main() -> None:
    """执行无网请求 Runtime 冒烟验证。"""
    with TemporaryDirectory() as root:
        store = RequestRecordStore(Path(root), durable=False)
        provider = _build_provider(store)
        response = provider.chat([], provider="fake", conversation_id="session-1")
        assert response.content == "ok"
        completed = store.list_requests(provider_id="fake", limit=1)[0]
        assert completed.status is RequestStatus.COMPLETED
        assert completed.session_id == "session-1"

        try:
            provider.stream_chat([], provider="fake")
        except RuntimeError:
            pass
        interrupted = store.list_requests(provider_id="fake", limit=1)[0]
        assert interrupted.status is RequestStatus.PARTIAL
        assert interrupted.first_token_at is not None

        asyncio.run(provider.async_chat([], provider="fake"))
        asyncio.run(_assert_async_stream_interruption(provider))
        assert store.count_requests() == 4
        store.flush()
        store.close()
    print("LLM provider runtime smoke: PASS")


if __name__ == "__main__":
    main()
