"""在 HTTP 边界拦截真实适配器请求，保证只探测草稿地址且无缓存副作用。"""

import json

import pytest
import requests

from core.llm.catalog import COMPATIBLE_PRESETS, CUSTOM_ADAPTER, get_provider_preset
from core.llm.config import LLMConfig
from core.llm.provider_draft import DraftIssue, DraftValidationError, ProviderDraft
from core.llm.provider_probe import ProbeStatus, probe_models

_API_KEY = "fake-header-value"
_ADDRESSES = {
    "deepseek": "https://api.deepseek.com",
    "kimi-coding": "https://api.kimi.com/coding/v1",
    "moonshotai-cn": "https://api.moonshot.cn/v1",
    "moonshotai": "https://api.moonshot.ai/v1",
    "groq": "https://api.groq.com/openai/v1",
}


def _response(payload, code=200):
    """构造 requests 的真实响应对象以覆盖编码和解析。"""
    response = requests.Response()
    response.status_code = code
    response._content = json.dumps(payload).encode()
    return response


@pytest.mark.parametrize(("key", "address"), _ADDRESSES.items())
def test_compatible_preset_request_uses_snapshot_only(key, address, mocker, config_file):
    """新预设均由既有兼容适配器驱动，基础路径、请求头和待提交状态独立。"""
    store = LLMConfig()
    draft = ProviderDraft.create(store, COMPATIBLE_PRESETS[key])
    assert draft.config.adapter == CUSTOM_ADAPTER
    draft.set_key(_API_KEY)
    request = mocker.patch.object(requests.Session, "request", autospec=True)
    close = mocker.patch.object(requests.Session, "close", autospec=True)
    request.return_value = _response({"data": [{"id": "demo-model"}]})
    snapshot = draft.request_snapshot()
    draft.config.base_url = "https://other.invalid"
    draft.set_key("replacement")
    result = probe_models(key, snapshot)
    assert result.status is ProbeStatus.OK and result.models[0]["id"] == "demo-model"
    session = request.call_args.args[0]
    assert session.headers["Authorization"] == f"Bearer {_API_KEY}"
    assert request.call_args.kwargs["url"] == address + "/models"
    assert request.call_args.kwargs["method"] == "GET"
    assert request.call_args.kwargs["allow_redirects"] is False
    close.assert_called_once_with(session)
    assert not store.get_all_providers() and store.version == 0
    assert store.load_models_cache(key) is None
    assert _API_KEY not in config_file.read_text(encoding="utf-8")


@pytest.mark.parametrize(("key", "path", "payload"), [
    ("ollama", "http://localhost:11434/api/tags", {"models": [{"name": "local-model"}]}),
    (None, "http://localhost:1234/v1/models", {"data": [{"id": "local-model"}]}),
])
def test_keyless_local_model_discovery(key, path, payload, mocker):
    """本地服务允许无密钥，Ollama 原生路径与自定义协议分别解析。"""
    store = LLMConfig()
    draft = ProviderDraft.create(store, get_provider_preset(key) if key else None)
    if not key:
        draft.config.base_url = "http://localhost:1234/v1/"
    request = mocker.patch.object(requests.Session, "request", autospec=True)
    request.return_value = _response(payload)
    result = probe_models(draft.instance_id, draft.request_snapshot())
    session = request.call_args.args[0]
    assert request.call_args.kwargs["url"] == path
    assert "Authorization" not in session.headers
    assert result.status is ProbeStatus.OK and result.models[0]["id"] == "local-model"
    assert not store.get_all_providers()


@pytest.mark.parametrize(("code", "data", "status"), [
    (401, {"error": _API_KEY}, ProbeStatus.AUTH),
    (403, {}, ProbeStatus.AUTH),
    (302, {"data": []}, ProbeStatus.FAILED),
    (500, {}, ProbeStatus.FAILED),
    (200, {"error": _API_KEY}, ProbeStatus.INVALID),
    (200, {"data": "incorrect"}, ProbeStatus.INVALID),
    (200, {"data": [{}]}, ProbeStatus.INVALID),
    (200, {"data": []}, ProbeStatus.OK),
])
def test_no_false_success_or_cached_substitute(code, data, status, mocker):
    """严格区分真实空列表、无效响应和请求失败，不输出响应体或回退到历史缓存。"""
    store = LLMConfig()
    draft = ProviderDraft.create(store, get_provider_preset("openai"))
    draft.set_key(_API_KEY)
    store.save_models_cache("openai", [{"id": "cached"}])
    mocker.patch.object(requests.Session, "request", return_value=_response(data, code))
    result = probe_models("openai", draft.request_snapshot())
    assert result.status is status and not result.models
    assert _API_KEY not in repr(result)
    assert store.load_models_cache("openai") == [{"id": "cached"}]


def test_timeout_disposes_connection_without_exposing_headers(mocker):
    """错误内容可能由服务端提供，只能显示稳定错误类别，不能回显密钥。"""
    store = LLMConfig()
    draft = ProviderDraft.create(store, get_provider_preset("glm"))
    draft.set_key(_API_KEY)
    logger = mocker.patch("core.llm.provider_probe.LoggerManager").return_value
    close = mocker.patch.object(requests.Session, "close")
    mocker.patch.object(requests.Session, "request", side_effect=requests.Timeout(_API_KEY))
    result = probe_models("glm", draft.request_snapshot())
    assert result.status is ProbeStatus.TIMEOUT
    assert _API_KEY not in str(logger.mock_calls)
    close.assert_called_once()


def test_static_model_list_is_not_proof_of_connectivity():
    """无列表接口的内置目录不能假装检测通过；必填密钥缺失不发请求。"""
    store = LLMConfig()
    for key, expected in [("minimax", DraftIssue.UNSUPPORTED), ("deepseek", DraftIssue.KEY)]:
        draft = ProviderDraft.create(store, get_provider_preset(key))
        with pytest.raises(DraftValidationError) as failure:
            draft.request_snapshot()
        assert failure.value.issue is expected
