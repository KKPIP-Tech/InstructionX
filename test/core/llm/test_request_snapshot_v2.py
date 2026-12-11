"""Request 配置快照在模型缓存缺失时的回退测试。"""

from types import SimpleNamespace

from core.llm.config import ProviderConfig
from core.llm.llm_provider import LLMProvider


def test_request_snapshot_uses_configured_custom_model_when_cache_is_empty():
    """离线配置模型的定价需要进入 Request 快照。"""
    config = ProviderConfig(
        name="测试实例",
        adapter="openai-compatible",
        chat_model="model-a",
        custom_models=[
            {
                "id": "model-a",
                "name": "Model A",
                "input_price_per_1m": 1.5,
                "output_price_per_1m": 3.0,
            }
        ],
    )
    owner = object.__new__(LLMProvider)
    owner._config = SimpleNamespace(
        version=4,
        get_provider=lambda provider_name: config,
    )
    owner._models_cache = {}
    provider = SimpleNamespace(
        provider_type="openai-compatible",
        chat_model="model-a",
        base_url="https://example.invalid/v1",
    )

    snapshot = owner._request_config_snapshot("provider-a", provider, None)

    assert snapshot.model_id == "model-a"
    assert snapshot.model_snapshot["name"] == "Model A"
    assert snapshot.pricing_snapshot == {
        "input_price_per_1m": 1.5,
        "output_price_per_1m": 3.0,
    }
