"""可控网络边界与迟到回包，使用真实 Qt 信号和线程池。"""

import json
import threading

import pytest
import requests
from PySide6.QtCore import QThreadPool, Qt, QTimer
from shiboken6 import isValid

from core.i18n import tr
from core.llm.llm_provider import LLMProvider
from core.llm.provider_probe import ProbeResult, ProbeStatus
from ui.settings.providers import editor as editor_module
from ui.settings.providers import probe as probe_module

_WAIT = 5000


def _response(models: list[str], status: int = 200) -> requests.Response:
    """通过真实适配器解析合成响应。"""
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps({"data": [{"id": model} for model in models]}).encode()
    return result


@pytest.fixture
def private_pool(mocker):
    """按用例回收请求，避免等待全局线程池中的无关任务。"""
    pool = QThreadPool()
    mocker.patch.object(probe_module, "QThreadPool").globalInstance.return_value = pool
    yield pool
    assert pool.waitForDone(_WAIT)


def test_check_is_read_only_and_fetch_is_deferred(opened, private_pool, qtbot):
    """检测只返回连接状态；获取仅在点击保存后更新缓存，聊天开关始终不变。"""
    page = opened.page
    before = opened.path.read_bytes(), opened.cache.read_bytes(), opened.store.version
    opened.request.side_effect = [_response(["check-only"]), _response(["alpha", "beta"])]
    page.cards[opened.key].edit.click()
    editor = page.editor
    editor.fields.chat.click()
    editor.fields.check.click()
    qtbot.waitUntil(lambda: not editor.probe.busy)
    assert editor.status.text() == tr("dialog_llm_settings", "detail.check.status_ok", count=1)
    assert editor.draft.models.pending is None
    assert not editor.draft.config.enabled_chat
    editor.fields.key.setText("synthetic-new-key")
    assert editor.status.isHidden()
    editor.models.fetch.click()
    qtbot.waitUntil(lambda: not editor.probe.busy)
    assert [entry["id"] for entry in editor.draft.models.pending] == ["alpha", "beta"]
    assert editor.default.combo.findData("alpha") != -1
    assert editor.default.combo.findData("check-only") == -1
    assert (opened.path.read_bytes(), opened.cache.read_bytes(), opened.store.version) == before
    page.save.click()
    assert [row["id"] for row in opened.store.load_models_cache(opened.key)] == ["alpha", "beta"]
    assert not opened.store.get_provider(opened.key).enabled_chat
    assert LLMProvider._instance is None
    assert opened.request.call_count == 2


@pytest.mark.parametrize("change", ["key", "address", "cancel", "close"])
def test_late_network_result_cannot_mutate_new_state(opened, private_pool, change, qtbot):
    """让后台请求停在 HTTP 边界，再从主线程更换凭据、地址或关闭，最后放行。"""
    started, release = threading.Event(), threading.Event()
    main_thread = threading.get_ident()

    def reply(*args, **kwargs):
        assert threading.get_ident() != main_thread
        started.set()
        assert release.wait(_WAIT / 1000)
        return _response(["stale-result"])

    snapshot = opened.path.read_bytes(), opened.cache.read_bytes()
    opened.request.side_effect = reply
    page = opened.page
    page.cards[opened.key].edit.click()
    editor = page.editor
    draft = editor.draft
    editor.models.fetch.click()
    try:
        qtbot.waitUntil(started.is_set)
        assert editor.probe.busy and not page.save.isEnabled()
        _interrupt(opened, change, qtbot)
    finally:
        release.set()
    assert private_pool.waitForDone(_WAIT)
    assert not draft.models.pending
    assert (opened.path.read_bytes(), opened.cache.read_bytes()) == snapshot
    assert opened.request.call_count == 1


def _interrupt(state, change, qtbot):
    """覆盖编辑器存活和已销毁两类取消路径。"""
    editor, page = state.page.editor, state.page
    if change == "close":
        assert state.dialog.close()
        qtbot.waitUntil(lambda: not isValid(editor))
    elif change == "cancel":
        page.cancel.click()
        page.cards["deepseek"].edit.click()
        assert page.editor is not editor
        qtbot.waitUntil(lambda: not isValid(editor))
    else:
        if change == "key":
            editor.fields.key.setText("new-test-key")
        else:
            editor.fields.address.setText("https://changed.invalid")
        assert not editor.probe.busy and page.save.isEnabled()
        assert editor.status.isHidden()


def test_already_queued_response_rejected_by_generation(opened, mocker, qtbot):
    """覆盖后台已投递、界面尚未处理时修改密钥的狭小时间窗。"""
    jobs = []
    mocker.patch.object(probe_module, "QThreadPool").globalInstance.return_value.start.side_effect = jobs.append
    results = [ProbeResult(ProbeStatus.OK, ({"id": key},)) for key in ("old", "new")]
    mocker.patch.object(probe_module, "probe_models", side_effect=results)
    opened.page.cards[opened.key].edit.click()
    editor = opened.page.editor
    editor.models.fetch.click()
    jobs[0].run()
    assert editor.probe.busy
    editor.fields.key.setText("replacement-test-key")
    editor.models.fetch.click()
    jobs[1].run()
    qtbot.waitUntil(lambda: not editor.probe.busy)
    assert editor.draft.models.pending == [{"id": "new"}]
    assert editor.default.combo.findData("old") == -1
    assert editor.default.combo.findData("new") != -1


@pytest.mark.parametrize(("status", "key"), [
    (ProbeStatus.AUTH, "probe.auth"), (ProbeStatus.FAILED, "probe.failed"),
    (ProbeStatus.INVALID, "probe.invalid"), (ProbeStatus.TIMEOUT, "probe.timeout"),
    (ProbeStatus.UNSUPPORTED, "probe.unsupported"),
])
def test_error_feedback_does_not_replace_previous_models(opened, mocker, private_pool, qtbot, status, key):
    """服务错误、超时及无效响应后仍可重试，不清空模型或默认项。"""
    mocker.patch.object(probe_module, "probe_models", return_value=ProbeResult(status))
    opened.page.cards[opened.key].edit.click()
    editor = opened.page.editor
    before = editor.draft.models.entries()
    editor.models.fetch.click()
    qtbot.waitUntil(lambda: not editor.probe.busy)
    assert editor.status.text() == tr("settings", key)
    assert editor.models.fetch.isEnabled() and opened.page.save.isEnabled()
    assert editor.draft.models.entries() == before
    assert not editor.draft.dirty


def test_explicit_sync_only_changes_checked_draft_entries(opened, private_pool, qtbot):
    """用真实同步预览仅选中一个新增和一个仅本地项，保存前原配置保持不变。"""
    before = opened.path.read_bytes(), opened.cache.read_bytes()
    opened.request.side_effect = [_response(["new", "skip", "remote"])]
    opened.page.cards[opened.key].edit.click()
    editor = opened.page.editor
    editor.advanced.click()
    seen = []

    def select_items(sync):
        seen.append(not sync.apply_button.isEnabled())
        for index in range(sync.items.count()):
            item = sync.items.item(index)
            if item.data(Qt.ItemDataRole.UserRole) in {"custom", "new"}:
                item.setCheckState(Qt.CheckState.Checked)
        sync.accept()

    preview = editor_module.ModelSyncDialog
    original = preview.exec

    def review(dialog):
        QTimer.singleShot(0, lambda: select_items(dialog))
        return original(dialog)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(preview, "exec", review)
        editor.sync.click()
        qtbot.waitUntil(lambda: bool(seen))
    assert seen == [True]
    assert {row["id"] for row in editor.draft.models.entries()} == {"embed", "new", "remote"}
    assert editor.draft.config.chat_model == "" and editor.draft.config.embedding_model == "embed"
    assert (opened.path.read_bytes(), opened.cache.read_bytes()) == before
    assert editor.draft.models.pending is None


def test_paid_check_needs_confirmation_and_is_isolated(opened, mocker):
    """拒绝检查不创建任务，同意时仅向检查窗口传递启用模型和独立配置快照。"""
    opened.page.cards[opened.key].edit.click()
    editor = opened.page.editor
    editor.advanced.setChecked(True)
    editor.models._rows[0].enabled.click()
    editor.fields.key.setText("current-test-only")
    mocker.patch.object(editor_module, "confirm", side_effect=[False, True])
    health = mocker.patch.object(editor_module, "HealthCheckDialog")
    editor.health.click()
    health.assert_not_called()
    editor.health.click()
    health.return_value.exec.assert_called_once()
    call = health.call_args
    assert len(call.args[2]) == 2
    assert call.kwargs["snapshot"].api_key == "current-test-only"
    assert call.kwargs["snapshot"] is not editor.draft.config
    assert LLMProvider._instance is None
    opened.request.assert_not_called()
