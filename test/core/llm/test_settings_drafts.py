"""Provider 草稿的隔离、提交、冲突、模型覆写及运行时读取。"""

from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier
from unittest.mock import Mock

import pytest

from core.llm.catalog import COMPATIBLE_PRESETS, CUSTOM_ADAPTER, PROVIDER_PRESETS, get_provider_preset
from core.llm.config import EVENT_PROVIDERS_CHANGED, LLMConfig, ProviderConfig, ProviderConflictError
from core.llm.llm_provider import get_llm_provider
from core.llm.provider_draft import DraftIssue, DraftValidationError, ProviderDraft

_ID = "stable-id"
_SYNTHETIC = "synthetic-test-key"
_BASE = "https://gateway.invalid/v1"


def _register(store):
    """构造含旧版扩展、非默认排序和模型能力的已安装实例。"""
    store.add_provider(_ID, ProviderConfig(
        name="原实例", api_key=_SYNTHETIC, base_url=_BASE, adapter=CUSTOM_ADAPTER,
        chat_model="original", embedding_model="vector", enabled_embedding=True, order=17,
        plugin_data={"rules": ["original"]}, cache_fields={"tokens": ["cached"]},
        custom_models=[{"id": "original", "name": "原模型", "future": {"flag": True}}],
    ))


def test_discard_and_commit_are_isolated(config_file):
    """放弃草稿不产生副作用，保存只通知一次，读取文件仍符合旧版 schema。"""
    store = LLMConfig()
    _register(store)
    listener = Mock()
    store.subscribe(listener)
    original = config_file.read_bytes()
    version = store.version
    abandoned = ProviderDraft.edit(store, _ID)
    abandoned.config.cache_fields["tokens"].clear()
    abandoned.config.extra["plugin_data"]["rules"].append("temporary")
    abandoned.models.put({"id": "original", "name": "不保存"})
    abandoned.set_key("discarded")
    assert config_file.read_bytes() == original
    assert store.version == version
    current = store.get_provider(_ID)
    assert current.cache_fields["tokens"] == ["cached"]
    assert current.extra["plugin_data"] == {"rules": ["original"]}
    assert current.extra["custom_models"][0]["name"] == "原模型"
    draft = ProviderDraft.edit(store, _ID)
    assert not draft.dirty
    draft.config.name = "改名"
    draft.models.put({"id": "original", "name": "新标题"})
    assert draft.dirty and draft.save()
    listener.assert_called_once_with(EVENT_PROVIDERS_CHANGED, _ID)
    assert store.version == version + 1
    draft.config.extra.clear()
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert raw["version"] == 2 and list(raw["providers"]) == [_ID]
    assert _SYNTHETIC not in config_file.read_text(encoding="utf-8")
    LLMConfig._instance = None
    after = LLMConfig().get_provider(_ID)
    assert after.order == 17 and after.api_key == _SYNTHETIC
    assert after.extra["custom_models"][0]["future"] == {"flag": True}
    assert after.extra["plugin_data"]["rules"] == ["original"]
    assert after.name == "改名" and after.chat_model == "original" and after.enabled_embedding


@pytest.mark.parametrize("action", ["save", "delete"])
def test_main_file_failure_has_no_visible_side_effect(config_file, action, mocker):
    """原子替换失败不能污染生效实例、缓存、通知和版本，且保留草稿供重试。"""
    store = LLMConfig()
    _register(store)
    store.save_models_cache(_ID, [{"id": "old"}])
    original = config_file.read_bytes()
    version = store.version
    listener = Mock()
    store.subscribe(listener)
    draft = ProviderDraft.edit(store, _ID)
    draft.config.name = "保持在表单"
    draft.models.stage_fetched([{"id": "new"}])
    mocker.patch("core.llm.config.os.replace", side_effect=OSError("模拟只读目录"))
    with pytest.raises(OSError):
        getattr(draft, action)()
    assert config_file.read_bytes() == original and not config_file.with_suffix(".json.tmp").exists()
    assert store.get_provider(_ID).name == "原实例"
    assert draft.config.name == "保持在表单"
    assert store.version == version
    assert store.load_models_cache(_ID) == [{"id": "old"}]
    listener.assert_not_called()


def test_cache_failure_is_distinct_from_provider_save(mocker):
    """派生缓存失败仍应发布已经落盘的主配置，不能误导用户重建重复实例。"""
    store = LLMConfig()
    draft = ProviderDraft.create(store, get_provider_preset("groq"))
    draft.models.stage_fetched([{"id": "staged"}])
    mocker.patch.object(store, "_save_models_cache", side_effect=OSError("写入失败"))
    assert not draft.save()
    assert store.get_provider(draft.instance_id).name == "Groq"
    assert store.version == 1


def test_two_writers_cannot_overwrite_same_snapshot():
    """两个真实线程提交同一实例，必须只接受一个版本，另一个明确报告冲突。"""
    store = LLMConfig()
    _register(store)
    barrier = Barrier(2)
    old_version = store.version

    def write(name):
        draft = ProviderDraft.edit(store, _ID)
        draft.config.name = name
        barrier.wait(timeout=5)
        try:
            draft.save()
        except ProviderConflictError:
            return None
        return name

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(write, ["甲", "乙"]))
    assert results.count(None) == 1
    assert store.get_provider(_ID).name in results
    assert store.version == old_version + 1


def test_stale_update_delete_and_new_id_conflicts():
    """其他实例更新不阻挡本次提交，重名新增与过期删除都不能覆盖新配置。"""
    store = LLMConfig()
    first = ProviderDraft.create(store, get_provider_preset("deepseek"))
    stale = ProviderDraft.create(store, get_provider_preset("deepseek"))
    first.save()
    with pytest.raises(ProviderConflictError):
        stale.save()
    next_draft = ProviderDraft.create(store, get_provider_preset("deepseek"))
    assert next_draft.instance_id.startswith("deepseek-")
    assert next_draft.config.order == 1
    old = ProviderDraft.edit(store, first.instance_id)
    next_draft.save()
    old.config.name = "新名称"
    old.save()
    with pytest.raises(ProviderConflictError):
        old.delete()
    assert store.get_provider(first.instance_id).name == "新名称"
    assert store.get_provider(next_draft.instance_id) is not None


@pytest.mark.parametrize("address", [
    "https://elsewhere.invalid", "http://gateway.invalid/v1", "https://gateway.invalid:80/v1",
])
def test_origin_change_requires_new_key_even_before_probe(address):
    """协议、主机或端口变化后，不能用旧密钥探测或者保存到新地址。"""
    store = LLMConfig()
    _register(store)
    draft = ProviderDraft.edit(store, _ID)
    draft.config.base_url = address
    for operation in (draft.request_snapshot, draft.save):
        with pytest.raises(DraftValidationError) as exc:
            operation()
        assert exc.value.issue is DraftIssue.REENTER and _SYNTHETIC not in str(exc.value)
    draft.set_key("replacement")
    assert draft.request_snapshot().api_key == "replacement"
    draft.set_key(None)
    with pytest.raises(DraftValidationError):
        draft.save()
    draft.set_key("")
    assert draft.save()
    assert store.get_provider(_ID).api_key == ""


@pytest.mark.parametrize("url", [
    "", "ftp://example.invalid", "https://user:pass@host.invalid", "http://127.0.0.1:0",
    "https://[", "http://local host", "https://gateway.invalid/?secret=value", "https://host.invalid/#x",
])
def test_custom_address_validation(url):
    """无效地址和包含凭据的地址不能进入请求或保存路径。"""
    store = LLMConfig()
    draft = ProviderDraft.create(store, None)
    draft.config.name = "自定义"
    draft.config.base_url = url
    for operation in (draft.save, draft.request_snapshot):
        with pytest.raises(DraftValidationError) as exc:
            operation()
        assert exc.value.issue is DraftIssue.ADDRESS
    assert not store.get_all_providers()


def test_models_merge_cache_override_and_deletion():
    """缓存与预设只覆盖或隐藏，自建模型真正删除，不复用旧地址或已删除实例的缓存。"""
    store = LLMConfig()
    _register(store)
    store.save_models_cache(_ID, {"timestamp": 1, "models": [{"id": "vector", "support_embedding": True}]})
    draft = ProviderDraft.edit(store, _ID)
    assert draft.models.default_ids(embedding=True) == ["vector"]
    draft.models.remove("vector")
    assert draft.config.embedding_model == ""
    assert not draft.models.default_ids(embedding=True)
    assert any(row.get("hidden") for row in draft.models.entries(include_hidden=True))
    draft.models.put({"id": "vector", "hidden": False})
    assert draft.models.default_ids(embedding=True) == ["vector"]
    draft.models.remove("original")
    assert draft.config.chat_model == ""
    assert "original" not in [row["id"] for row in draft.models.entries(include_hidden=True)]
    draft.models.stage_fetched([{"id": "staged"}])
    assert draft.models.default_ids() == ["staged"]
    draft.config.base_url = "https://gateway.invalid:443/v2"
    assert draft.models.pending is None
    assert draft.save()
    assert store.load_models_cache(_ID) is None
    store.save_models_cache(_ID, [{"id": "obsolete"}])
    ProviderDraft.edit(store, _ID).delete()
    assert store.load_models_cache(_ID) is None
    assert not store.get_all_providers()


def test_runtime_accessors_refresh_after_save_without_network(mocker):
    """旧插件立即查询和删除均能看到已保存快照，不触发模型探测。"""
    request = mocker.patch("requests.Session.request", side_effect=AssertionError("不应联网"))
    store = LLMConfig()
    runtime = get_llm_provider()
    for key, preset in {**PROVIDER_PRESETS, **COMPATIBLE_PRESETS}.items():
        draft = ProviderDraft.create(store, preset)
        draft.set_key(_SYNTHETIC)
        assert draft.save()
        assert runtime.get_provider(key).base_url == preset.default_base_url
    draft = ProviderDraft.edit(store, "deepseek")
    draft.config.enabled_chat = False
    draft.save()
    assert "deepseek" not in runtime.get_enabled_providers()
    ProviderDraft.edit(store, "deepseek").delete()
    assert "deepseek" not in runtime.get_all_providers()
    request.assert_not_called()
