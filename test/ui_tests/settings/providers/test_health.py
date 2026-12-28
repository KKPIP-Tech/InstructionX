"""逐模型检查使用当前实例的隔离连接，取消或窗口释放后不再访问后续模型。"""

import json
from threading import Event

import pytest
import requests
from PySide6.QtCore import QThreadPool
from shiboken6 import isValid

from core.llm.llm_provider import LLMProvider
from core.llm.provider_draft import ProviderDraft
from core.llm.provider_probe import probe_model
from ui.dialog.llm_settings import HealthCheckDialog
from ui.dialog.llm_settings import health_check_dialog as health_module

_WAIT_MS = 5000


def _result(data: dict) -> requests.Response:
    """构造足以让正式适配器判断对话、嵌入是否成功的响应。"""
    response = requests.Response()
    response.status_code = requests.codes.ok
    response._content = json.dumps(data).encode()
    return response


def test_health_uses_only_the_current_snapshot_and_correct_capabilities(opened, qtbot):
    """真实运行线程池和响应解析，验证无额外 GET，也不落盘或初始化全局服务。"""
    before = opened.path.read_bytes(), opened.cache.read_bytes(), opened.store.version
    draft = ProviderDraft.edit(opened.store, opened.key)
    draft.config.base_url = "https://test-only.invalid/v1"
    draft.set_key("only-for-this-snapshot")
    snapshot = draft.connection_snapshot()
    entries = [{"id": "a"}, {"id": "b", "capabilities": ["embedding"]}]
    opened.request.side_effect = [
        _result({"choices": [{"message": {"content": "ok"}}]}),
        _result({"data": [{"embedding": [0.5]}]}),
    ]
    dialog = HealthCheckDialog(opened.key, "检查", entries, opened.dialog, snapshot=snapshot)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: not dialog._running, timeout=_WAIT_MS)
    assert dialog._done_count == dialog._ok_count == 2
    calls = opened.request.call_args_list
    assert [call.kwargs["method"] for call in calls] == ["POST", "POST"]
    assert [call.kwargs["url"] for call in calls] == [
        "https://test-only.invalid/v1/chat/completions", "https://test-only.invalid/v1/embeddings",
    ]
    assert calls[0].kwargs["json"]["max_tokens"] == 1
    assert calls[1].kwargs["json"]["model"] == "b"
    assert all(call.args[0].max_redirects == 0 for call in calls)
    assert (opened.path.read_bytes(), opened.cache.read_bytes(), opened.store.version) == before
    assert LLMProvider._instance is None
    dialog.accept()


@pytest.mark.parametrize("close", [False, True])
def test_cancel_does_not_wait_or_start_later_models(opened, mocker, qtbot, close, qapp):
    """请求未完成时可立即取消或释放窗口，结束后不覆盖已取消状态。"""
    entered, release = Event(), Event()
    pool = QThreadPool()
    mocker.patch.object(health_module, "QThreadPool").globalInstance.return_value = pool

    def delayed(*args, **kwargs):
        entered.set()
        assert release.wait(_WAIT_MS / 1000)
        return _result({"choices": [{"message": {"content": "ok"}}]})

    opened.request.side_effect = delayed
    draft = ProviderDraft.edit(opened.store, opened.key)
    dialog = HealthCheckDialog(opened.key, "检查", [{"id": "a"}, {"id": "b"}], opened.dialog,
                               snapshot=draft.connection_snapshot())
    dialog.show()
    try:
        qtbot.waitUntil(entered.is_set)
        dialog._action_btn.click()
        assert not dialog._running and dialog._done_count == 0
        if close:
            dialog.reject()
            dialog.deleteLater()
            qtbot.waitUntil(lambda: not isValid(dialog))
    finally:
        release.set()
        assert pool.waitForDone(_WAIT_MS)
    assert opened.request.call_count == 1
    if not close:
        qapp.processEvents()
        assert dialog._done_count == 0
        dialog.close()


def test_health_failure_has_no_secret_or_retries(opened, mocker):
    """即使请求异常包含敏感文本，检查结果及日志只显示错误分类。"""
    logger = mocker.patch("core.llm.provider_probe.LoggerManager").return_value
    opened.request.side_effect = requests.Timeout("sensitive-example")
    draft = ProviderDraft.edit(opened.store, opened.key)
    draft.config.extra["max_retries"] = 4
    result = probe_model(opened.key, draft.connection_snapshot(), {"id": "a"})
    assert not result.ok and result.error
    assert "sensitive-example" not in str(logger.mock_calls)
    assert "sensitive-example" not in str(result)
    opened.request.assert_called_once()
