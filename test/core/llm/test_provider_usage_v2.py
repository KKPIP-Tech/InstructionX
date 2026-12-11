"""Provider Usage、缓存和 Reasoning 解析测试。"""

from core.llm.providers.base import BaseProvider
from core.llm.provider_interface import UsageInfo
from core.llm.types_cache import CacheInfo


def _provider(cache_info):
    """构造只用于 Usage 解析的 Provider 替身。"""
    provider = object.__new__(BaseProvider)
    provider._parse_cache_info = lambda response: cache_info
    return provider


def test_parse_usage_preserves_cache_reasoning_and_source():
    """完整缓存字段和 Reasoning Token 需要保留真实来源。"""
    provider = _provider(CacheInfo(cached_tokens=20, new_tokens=80, metrics_available=True))
    usage = BaseProvider._parse_usage(provider, {
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 40,
            "total_tokens": 140,
            "cache_creation_input_tokens": 5,
            "completion_tokens_details": {"reasoning_tokens": 12},
        }
    })

    assert isinstance(usage, UsageInfo)
    assert usage.cache_read_tokens == 20
    assert usage.cache_creation_tokens == 5
    assert usage.reasoning_tokens == 12
    assert usage.source == "provider_reported"
    assert usage.cache_metrics_available is True


def test_parse_usage_does_not_invent_cache_metrics():
    """缓存配置关闭或字段缺失时保留不可用语义。"""
    provider = _provider(CacheInfo(cached_tokens=0, new_tokens=100, metrics_available=False))
    usage = BaseProvider._parse_usage(provider, {
        "usage": {
            "input_tokens": 100,
            "output_tokens": 5,
            "total_tokens": 105,
            "cache_read_input_tokens": 20,
        }
    })

    assert usage.cache_read_tokens == 20
    assert usage.cache_creation_tokens is None
    assert usage.cache_metrics_available is False
