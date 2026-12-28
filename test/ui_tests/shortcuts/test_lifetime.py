"""T24 反复切页、热重载、异步写入与退出时的窗口资源回收。"""

import gc
from concurrent.futures import Future
from types import SimpleNamespace
from weakref import ref

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QLineEdit

from core.interfaces import CommandResult, CommandStatus, PendingCommand
from ui.main_window import InstructionXMainWindow
from ui.shortcuts.codec import normalize


_ROUNDS = 24
_PLUGIN = "same-install"
_OPERATION = f"plugin/{_PLUGIN}/run"
_CONTROL = Qt.KeyboardModifier.ControlModifier


def _declare(plugin):
    plugin.runs = []

    def run(context):
        plugin.runs.append(context.owner)
        return CommandResult(CommandStatus.SUCCESS)

    plugin.operation = plugin.commands.register(
        "run", title="执行", handler=run, default_bindings=("F8", "F7, Ctrl+F"),
    )


def _collect():
    """Qt 的延后删除与 Python 的循环引用回收是两个独立步骤。"""
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    gc.collect()


def _assert_once(h, count):
    """只统计宿主安装的动作，不假定一个独立的 Qt 标准键只能有一个别名。"""
    actions = h.service.actions
    attached = h.window.actions()
    assert len(attached) == count
    assert all(attached.count(action) == 1 for action in actions.actions.values())
    actual = [normalize(key) for action in actions.actions.values() for key in action.shortcuts()]
    planned = [key for values in actions.routes.values() for key in values if len(key) == 1]
    assert len(actual) == len(set(actual)) == len(planned)
    assert set(actual) == set(planned)


def _replace_once(h, qtbot, count, previous):
    plugin = h.install(_PLUGIN, _declare)
    h.open(plugin)
    if previous:
        previous.dispose()
    _assert_once(h, count + 1)
    qtbot.keyClick(plugin.page, Qt.Key.Key_F8)
    qtbot.keyClick(plugin.page, Qt.Key.Key_F7)
    qtbot.keyClick(plugin.page, Qt.Key.Key_F, _CONTROL)
    h.press()
    assert plugin.runs == [plugin.owner, plugin.owner] and plugin.writes == [(0, 7)]
    qtbot.keyClick(plugin.page, Qt.Key.Key_F7)
    assert h.service.chords.pending
    h.service.registry.revoke(_PLUGIN, plugin)
    assert not h.service.chords.pending and _OPERATION not in h.service.actions.actions
    h.window.work_area.clear(retain=(h.b,))
    h.open(h.b)
    _assert_once(h, count)
    return plugin.operation, ref(plugin), ref(plugin.page)


def test_repeated_reload_releases_instances_and_keeps_one_route(desktop, qtbot):
    """相同安装多轮热重载，上一代句柄不能改写新动作，也不能使旧插件和页面常驻。"""
    h = desktop
    h.open(h.b)
    count = len(h.window.actions())
    handle = None
    retired = []
    for _ in range(_ROUNDS):
        handle, plugin, root = _replace_once(h, qtbot, count, handle)
        retired.extend((plugin, root))
    _collect()
    assert all(item() is None for item in retired)
    assert not h.b.writes
    assert not h.service.chords.pending
    assert not h.service.menu.operations.actions()


def _start_save(h, future):
    plugin = h.install(_PLUGIN)
    plugin.save.side_effect = lambda ctx: PendingCommand(
        ctx.request_id, future, lambda: plugin.current == 0,
    )
    h.open(plugin)
    h.press()
    assert h.service.runner._guards
    h.service.registry.revoke(_PLUGIN, plugin)
    h.window.work_area.clear()
    h.open(h.b)
    return ref(plugin), ref(plugin.page)


def test_unfinished_write_only_keeps_request_identity(desktop, qtbot):
    """未来对象仍在写入时释放旧实例和版本谓词，但继续阻止同安装的下一次写入。"""
    h = desktop
    future = Future()
    plugin, page = _start_save(h, future)
    _collect()
    assert plugin() is None and page() is None
    assert not h.service.runner._guards and h.service.runner._busy
    replacement = h.install(_PLUGIN)
    h.open(replacement)
    h.press()
    assert not replacement.save.called
    future.set_result(CommandResult(CommandStatus.SUCCESS))
    qtbot.waitUntil(h.service.menu.save.isEnabled)
    assert not h.success.called
    h.press()
    assert replacement.save.call_count == 1


def test_shutdown_with_live_chord_cannot_reenter(desktop, qtbot):
    """退出时撤回待续键并禁用已发布动作，过期菜单回调、计时器和旧句柄均无效。"""
    h = desktop
    plugin = h.install(_PLUGIN, _declare)
    h.open(plugin)
    service = h.service
    action = service.actions.actions[_OPERATION]
    qtbot.keyClick(plugin.page, Qt.Key.Key_F7)
    serial = service.chords.pending.serial
    h.window.prepare_shutdown()
    h.window.prepare_shutdown()
    service.chords._expire(serial)
    action.trigger()
    service.menu.save.trigger()
    plugin.operation.dispose()
    plugin.commands.invalidate()
    _collect()
    assert not plugin.runs and not plugin.writes
    assert not service.chords.pending and not service.chords.hint.isVisible()
    assert not service.registry.published() and not service.mount.current
    assert not service.actions.installed and not service.actions.routes
    assert all(not item.shortcuts() and not item.isEnabled() for item in service.actions.actions.values())


def test_deferred_window_deletion_disarms_before_actions_die(qapp, qtbot, mocker):
    """宿主直接销毁窗口也须先冻结注册表，避免根控件销毁时重建已释放的菜单。"""
    provider = mocker.patch("ui.main_window.DataProvider").return_value
    provider.get_plugin_data.side_effect = lambda _id, key, ns, default: default
    manager = mocker.patch("ui.main_window.PluginManager").return_value
    manager.get_plugin_load_failures.return_value = []
    manager.get_service_health_issues.return_value = {}
    mocker.patch("ui.main_window.TrayIconManager")
    window = InstructionXMainWindow()
    registry = window._shortcuts.registry
    runner = window._shortcuts.runner
    plugin = SimpleNamespace(plugin_id=_PLUGIN, plugin_name="销毁检查", get_widget=QLineEdit)
    future = Future()
    with registry.loading(_PLUGIN) as batch:
        batch.commands.provide_save(lambda ctx: PendingCommand(ctx.request_id, future))
        batch.publish(plugin)
    window.show()
    window._on_skill_clicked(plugin)
    window._shortcuts.menu.save.trigger()
    assert runner._busy
    with qtbot.captureExceptions() as errors:
        window.hide()
        window.deleteLater()
        _collect()
        future.set_result(CommandResult(CommandStatus.SUCCESS))
        qapp.processEvents()
    assert not errors
    assert not runner._busy and not registry.published()
