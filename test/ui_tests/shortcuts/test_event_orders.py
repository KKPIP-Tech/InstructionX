"""复现 check-invariants 的三组事件顺序。只通过合成事件和测试存储驱动真实窗口。"""

from concurrent.futures import Future
from copy import deepcopy
from itertools import permutations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QPushButton

from core.commands.builtins import MANAGE_PLUGINS, PROVIDERS, SAVE
from core.commands.editor import EditError
from core.commands.preferences import SettingsError, defaults
from core.commands.runner import Refusal, Target
from core.interfaces import CommandResult, CommandStatus, PendingCommand
from ui.shortcuts.codec import parse


_INSTALL = "order-check"
_SUCCESS = CommandResult(CommandStatus.SUCCESS)
_CONTROL = Qt.KeyboardModifier.ControlModifier
_SAVE_EVENTS = {
    "edit": (), "revoke": (), "reload": ("revoke",),
    "other": (), "finish": (), "second": ("reload",),
}
_APPLY_EVENTS = {
    "preview": (), "accept": ("preview",), "apply": ("accept",),
    "fault": (), "external": (), "reload": (),
}
_CHORD_EVENTS = {
    "prefix": (), "suffix": ("prefix",), "focus": (), "reload": (),
    "timeout": (), "stale_timer": ("timeout",),
}


def _orders(events):
    """按前置约束枚举所有顺序，与交接时用 event_orders.py 得到的集合相同。"""
    dependencies = [(earlier, later) for later, required in events.items() for earlier in required]
    return [order for order in permutations(events)
            if all(order.index(earlier) < order.index(later) for earlier, later in dependencies)]


def _flush():
    """完成回执在 GUI 队列中处理。清空已退出页面的延后删除，不依赖实际延时。"""
    QApplication.sendPostedEvents(None, QEvent.Type.MetaCall)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def _open_new(h):
    plugin = h.install(_INSTALL)
    h.open(plugin)
    entry, = h.service.registry.entries(plugin.owner)
    return plugin, Target(plugin.owner, h.window.work_area.revision, SAVE, entry.serial)


def _save_order(h, order):
    future = Future()
    old = h.install(_INSTALL)
    old.save.side_effect = lambda ctx: PendingCommand(ctx.request_id, future, lambda: old.documents[0] == 7)
    h.open(old)
    h.success.reset_mock()
    h.press()
    assert old.save.call_count == 1 and h.service.runner._busy
    active = old
    for event in order:
        match event:
            case "edit":
                old.documents[0] += 1
            case "revoke":
                h.service.registry.revoke(_INSTALL, old)
                if active is old:
                    active = None
            case "reload":
                new, target = _open_new(h)
                active = new
            case "other":
                h.open(h.b)
                active = h.b
            case "finish":
                future.set_result(_SUCCESS)
                _flush()
                expected = active is old and old.documents[0] == 7
                assert h.success.call_count == int(expected), order
            case "second":
                status = h.service.runner.dispatch(target, "action")
                assert new.save.call_count == int(active is new and future.done()), order
                if active is new and not future.done():
                    assert status == Refusal.BUSY, order
    assert not h.service.runner._busy and not h.service.runner._guards, order
    assert old.save.call_count == 1 and not h.b.writes, order
    h.window.work_area.clear(retain=(h.b,))
    _flush()


def test_pending_save_orders(desktop):
    """保存、修改、撤销旧代次、再加载、切页和后台回执交错，不能错误覆盖或误报。"""
    orders = _orders(_SAVE_EVENTS)
    assert len(orders) == 120
    for order in orders:
        _save_order(desktop, order)


class Disk:
    """模拟支持故障注入及外部修改的持久层，仍走真实 ShortcutStore 和安装逻辑。"""

    def __init__(self, h):
        self.raw = defaults()
        self.failed = False
        self.writes = 0
        h.store.get_plugin_data.side_effect = lambda *_: deepcopy(self.raw)
        h.store.set_plugin_data.side_effect = self.write
        h.service.load_preferences(lambda: h.store)

    def write(self, owner, key, value, namespace, *, notify):
        """模拟单次原子写入。失败时保留旧数据且不增加成功次数。"""
        assert not notify
        if self.failed:
            raise OSError("注入写盘失败")
        self.writes += 1
        self.raw = deepcopy(value)


def _keys(host, name):
    return [key.toString() for key in host.actions.actions[name].shortcuts()]


def _apply_order(h, order):
    disk = Disk(h)
    draft = h.service.configuration.draft()
    stale = external = applied = False
    for event in order:
        match event:
            case "reload":
                h.install(_INSTALL)
                stale = True
            case "fault":
                disk.failed = True
            case "external":
                disk.raw["other_writer"] = True
                external = True
            case "preview":
                proposal = draft.preview(MANAGE_PLUGINS, parse("Ctrl+L"), parse("Ctrl+P"))
                assert proposal.transfer
            case "accept":
                draft.accept(proposal)
            case "apply":
                applied = _apply(h.service, draft, disk.failed or stale or external, order)
        _flush()
        expected = {MANAGE_PLUGINS: ["Ctrl+L"], PROVIDERS: []} if applied else {}
        assert disk.writes == int(applied) and disk.raw["overrides"] == expected, order
        assert h.service.configuration.document.raw["overrides"] == expected, order
        assert ("other_writer" in disk.raw) == external, order
        assert _keys(h.service, MANAGE_PLUGINS) == (["Ctrl+L"] if applied else ["Ctrl+P"]), order
        assert _keys(h.service, PROVIDERS) == ([] if applied else ["Ctrl+L"]), order


def _apply(host, draft, blocked, order):
    try:
        host.apply(draft)
    except (EditError, SettingsError):
        assert blocked and draft.dirty, order
        return False
    assert not blocked, order
    return True


def test_transfer_orders(desktop):
    """发布移交前后发生写入失败、外部修改或重载，磁盘与窗口始终保留完整的同一组绑定。"""
    orders = _orders(_APPLY_EVENTS)
    assert len(orders) == 120
    for order in orders:
        _apply_order(desktop, order)


def _mount_chord(h, button, calls):
    def record(ctx):
        calls.append(ctx.owner)
        return _SUCCESS

    def extra(plugin):
        plugin.commands.register("test", title="续键", handler=record,
                                 default_bindings=("Ctrl+K, Ctrl+F",))

    plugin = h.install(_INSTALL, extra)
    h.open(plugin)
    button.setFocus()
    _flush()
    return plugin.owner


def _chord_order(h, buttons, qtbot, order):
    calls, expected = [], []
    button, other = buttons
    chords = h.service.chords
    current = _mount_chord(h, button, calls)
    waiting = False
    serial = 0
    for event in order:
        match event:
            case "prefix":
                assert button.hasFocus(), order
                qtbot.keyClick(button, Qt.Key.Key_K, _CONTROL)
                assert chords.pending, order
                serial = chords.pending.serial
                waiting = True
            case "suffix":
                if waiting:
                    expected.append(current)
                qtbot.keyClick(button, Qt.Key.Key_F, _CONTROL)
                waiting = False
            case "reload":
                current = _mount_chord(h, button, calls)
                waiting = False
            case "focus":
                other.setFocus()
                button.setFocus()
                waiting = False
            case "timeout":
                chords._expire(serial)
                waiting = False
            case "stale_timer":
                chords._expire(serial - 1)
        _flush()
        assert bool(chords.pending) == waiting and calls == expected, order
    h.window.work_area.clear()
    _flush()


def test_chord_orders(desktop, qtbot):
    """旧计时器、焦点转移和重载穿插在首段、续键之前或之后，只有完整当前序列执行。"""
    buttons = QPushButton(desktop.window.skills_panel), QPushButton(desktop.window.skills_panel)
    for button in buttons:
        button.show()
    orders = _orders(_CHORD_EVENTS)
    assert len(orders) == 180
    for order in orders:
        _chord_order(desktop, buttons, qtbot, order)
