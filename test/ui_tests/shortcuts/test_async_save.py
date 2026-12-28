"""T20、T21 写入未确认、回执乱序、文档修订和窗口退出。"""

from concurrent.futures import Future
from threading import Thread
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from core.commands.builtins import SAVE
from core.commands.runner import Refusal, Target
from core.interfaces import CommandResult, CommandStatus, PendingCommand


SUCCESS = CommandResult(CommandStatus.SUCCESS)


def _pending(plugin, guard=None):
    """收集 GUI 线程提供的不可变业务快照和真实请求号。"""
    future = Future()

    def save(context):
        assert QThread.currentThread() == QApplication.instance().thread()
        plugin.writes.append((plugin.current, plugin.documents[plugin.current]))
        return PendingCommand(context.request_id, future, guard)

    plugin.save.side_effect = save
    return future


def _target(h, plugin):
    entry = h.service.registry.entries(plugin.owner)[0]
    return Target(plugin.owner, h.window.work_area.revision, SAVE, entry.serial)


def test_confirmed_completion_and_busy_across_reload(desktop, qtbot):
    """重载和迟到的同请求回执都不能提前放行下一次写入。"""
    h = desktop
    future = _pending(h.a)
    h.open(h.a)
    target = _target(h, h.a)
    h.press()
    ctx = h.a.save.call_args.args[0]
    assert ctx.command_id == SAVE and ctx.owner == h.a.owner
    assert h.service.runner.dispatch(target, "action") == Refusal.BUSY
    assert not h.service.menu.save.shortcuts() and not h.success.called
    h.service.runner.complete(target, ctx.request_id, future)
    h.service.registry.revoke("A", h.a)
    new = h.install("A")
    h.open(new)
    assert not h.service.menu.save.isEnabled()
    h.press()
    assert not new.writes and h.a.writes == [(0, 7)]
    future.set_result(SUCCESS)
    qtbot.waitUntil(h.service.menu.save.isEnabled)
    assert not h.success.called
    second = _pending(new)
    h.press()
    h.service.runner.complete(target, ctx.request_id, future)
    assert not h.service.menu.save.isEnabled() and len(new.writes) == 1
    second.set_result(SUCCESS)
    qtbot.waitUntil(lambda: h.success.call_count == 1)
    assert h.service.menu.save.isEnabled()


@pytest.mark.parametrize("change", ["edit", "switch", "unload", "dispose", "shutdown", "unchanged"])
def test_document_snapshot_and_worker_completion(desktop, qtbot, change):
    """修订 7 的后台写入不能清除修订 8，切页、撤销和卸载后不读取插件对象。"""
    h = desktop
    guard = Mock(side_effect=lambda: h.a.documents[h.a.current] == 7)
    future = _pending(h.a, guard)
    h.open(h.a)
    h.press()
    assert h.a.writes == [(0, 7)]
    actions = {
        "edit": lambda: h.a.documents.__setitem__(0, 8),
        "switch": lambda: h.open(h.b),
        "unload": lambda: h.service.registry.revoke("A", h.a),
        "dispose": h.a.handle.dispose,
        "shutdown": h.window.prepare_shutdown,
        "unchanged": lambda: None,
    }
    actions[change]()
    gui_threads = []
    h.success.side_effect = lambda *_: gui_threads.append(QThread.currentThread())
    worker = Thread(target=future.set_result, args=(SUCCESS,))
    worker.start()
    worker.join(timeout=2)
    assert not worker.is_alive() and not h.success.called
    qtbot.waitUntil(lambda: not h.service.runner._busy)
    QApplication.processEvents()
    assert h.success.call_count == (change == "unchanged")
    assert guard.call_count == (change in ("unchanged", "edit"))
    if change == "unchanged":
        assert gui_threads == [QApplication.instance().thread()]
    if change == "edit":
        assert h.a.documents[0] == 8
    assert not h.b.writes


@pytest.mark.parametrize(("status", "calls"), [
    (CommandStatus.NO_CHANGES, (0, 0, 1)),
    (CommandStatus.SUCCESS, (1, 0, 0)),
    (CommandStatus.CANCELLED, (0, 0, 0)),
    (CommandStatus.FAILED, (0, 1, 0)),
    (None, (0, 1, 0)),
    ("unknown", (0, 1, 0)),
    (RuntimeError("private_value"), (0, 1, 0)),
])
def test_only_explicit_business_results_count(desktop, status, calls, mocker):
    """异常、None 或非法终态不能显示成功，原始异常不可进入诊断日志。"""
    h = desktop
    logger = mocker.patch("ui.shortcuts.service.LoggerManager").return_value
    h.open(h.a)
    h.a.save.side_effect = status if isinstance(status, Exception) else None
    h.a.save.return_value = CommandResult(status) if status else None
    h.press()
    assert tuple(f.call_count for f in (h.success, h.error, h.info)) == calls
    assert "private_value" not in str(logger.method_calls)
    assert "private_value" not in str(h.error.call_args)
    assert h.service.menu.save.isEnabled()


@pytest.mark.parametrize("kind", ["ready", "cancel", "exception", "bad_id", "invalid"])
def test_already_completed_future_is_delivered_once(desktop, qtbot, kind):
    """已完成任务仍排入 GUI，取消、异常和错误请求号均不报告成功。"""
    h = desktop
    h.open(h.a)
    future = _pending(h.a)
    if kind == "cancel":
        future.cancel()
    elif kind == "exception":
        future.set_exception(OSError())
    else:
        future.set_result(None if kind == "invalid" else SUCCESS)
    if kind == "bad_id":
        h.a.save.side_effect = lambda ctx: PendingCommand("different", future)
    h.press()
    assert not h.service.menu.save.isEnabled()
    assert not h.success.called
    qtbot.waitUntil(h.service.menu.save.isEnabled)
    assert h.success.call_count == (kind == "ready")
    assert h.error.call_count == (kind in ("exception", "bad_id", "invalid"))
    assert h.a.save.call_count == 1
