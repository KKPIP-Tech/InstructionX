"""Provider 界面在测试专用目录使用真实存储、合成密钥和可控 HTTP 边界。"""

from types import SimpleNamespace

import pytest
import requests

from core.llm import config
from core.llm.catalog import COMPATIBLE_PRESETS
from core.llm.config import LLMConfig
from core.llm.provider_draft import ProviderDraft
from ui.settings import SettingsPage
from ui.settings.providers import ProviderPage


@pytest.fixture
def providers(settings_host, tmp_path, monkeypatch, mocker):
    """隔离配置和网络。失败清理也不能触发模态确认框或保存未提交数据。"""
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config, "CONFIG_FILE", tmp_path / "llm_providers.json")
    monkeypatch.setattr(config, "MODELS_CACHE_FILE", tmp_path / "llm_models_cache.json")
    monkeypatch.setattr(LLMConfig, "_instance", None)
    request = mocker.patch.object(requests.Session, "request", autospec=True)
    request.side_effect = AssertionError("配置界面触发了未授权的网络请求")
    store = LLMConfig()
    window = settings_host.window
    state = SimpleNamespace(
        store=store, host=settings_host, window=window, request=request,
        path=config.CONFIG_FILE, cache=config.MODELS_CACHE_FILE,
    )
    yield state
    dialog = window._settings_dialog
    if dialog:
        page = dialog._pages.get(SettingsPage.PROVIDERS)
        if isinstance(page, ProviderPage):
            page.discard()


@pytest.fixture
def seeded(providers):
    """保存两个同模板实例和一个带自定义模型、缓存与原密钥的兼容接口实例。"""
    store = providers.store
    for name in ("DeepSeek API", "DeepSeek 2"):
        draft = ProviderDraft.create(store, COMPATIBLE_PRESETS["deepseek"])
        draft.config.name = name
        draft.set_key("synthetic-test-only")
        draft.save()
    custom = ProviderDraft.create(store, None)
    custom.config.name = "LM Studio"
    custom.config.base_url = "http://localhost:1234/v1"
    custom.config.extra["extension"] = {"kept": True}
    custom.set_key("synthetic-local-secret")
    custom.models.put({"id": "custom", "name": "测试聊天", "extra_model_key": "keep"})
    custom.models.put({"id": "embed", "capabilities": ["embedding"]})
    custom.models.stage_fetched([{"id": "remote"}])
    custom.config.chat_model = "custom"
    custom.config.enabled_embedding = True
    custom.config.embedding_model = "embed"
    custom.save()
    providers.key = custom.instance_id
    return providers


@pytest.fixture
def opened(seeded, qtbot):
    """通过主窗口的 Ctrl+L 动作进入 Provider 列表。"""
    seeded.window._action_llm_settings.trigger()
    dialog = seeded.window._settings_dialog
    qtbot.waitUntil(dialog.isVisible)
    seeded.dialog = dialog
    seeded.page = dialog.stack.currentWidget()
    assert isinstance(seeded.page, ProviderPage)
    return seeded
