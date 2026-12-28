"""T23 实际 Qt 平台的标点、修饰键、菜单和本地文本编辑。"""

import sys
from unittest.mock import Mock

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import QPushButton

from core.commands.policy import Problem
from core.interfaces import CommandResult, CommandStatus
from ui.shortcuts.codec import native, parse, portable


_CTRL = Qt.KeyboardModifier.ControlModifier
_KEY = "plugin/platform/action"


def _declare(plugin):
    plugin.run = Mock(return_value=CommandResult(CommandStatus.SUCCESS))
    plugin.commands.register("action", title="标点组合", handler=plugin.run,
                             default_bindings=("Ctrl+,, Ctrl+F", "Ctrl+;", "Ctrl+Alt+Q"))


def test_punctuation_preserves_full_sequence_and_menu_label(desktop, qtbot):
    """标点键通过原生事件到达，逗号不是序列分割符，切换语言与目录也不重复追加提示。"""
    h = desktop
    plugin = h.install("platform", _declare)
    h.open(plugin)
    service = h.service
    action = service.actions.actions[_KEY]
    sequence = parse("Ctrl+,, Ctrl+F")
    assert portable(sequence) == "Ctrl+,, Ctrl+F"
    service.retranslate()
    service.refresh()
    assert action.text() == "标点组合\t" + native(sequence)
    assert service.catalog.captions[_KEY].title == "标点组合"
    button = QPushButton(h.window.skills_panel)
    button.show()
    button.setFocus()
    qtbot.waitUntil(button.hasFocus)
    qtbot.keyClick(button, Qt.Key.Key_Comma, _CTRL)
    assert service.chords.pending and not plugin.run.called
    qtbot.keyClick(button, Qt.Key.Key_F, _CTRL)
    assert plugin.run.call_count == 1
    qtbot.keyClick(button, Qt.Key.Key_Semicolon, _CTRL)
    assert plugin.run.call_count == 2
    action.trigger()
    assert plugin.run.call_count == 3


def test_group_switch_and_altgr_do_not_execute_host_commands(desktop, qapp, qtbot):
    """合成 AltGr 输入事件不触发窗口命令，保留非美式键盘布局的输入通道。"""
    h = desktop
    plugin = h.install("platform", _declare)
    h.open(plugin)
    if sys.platform != "darwin":
        assert h.service.catalog.keymap.rejected[_KEY, parse("Ctrl+Alt+Q")] == Problem.SYSTEM
    qtbot.keyClick(plugin.page, Qt.Key.Key_Comma, _CTRL)
    assert h.service.chords.pending
    modifiers = _CTRL | Qt.AltModifier | Qt.GroupSwitchModifier
    qapp.sendEvent(plugin.page, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Q, modifiers, "@"))
    assert h.service.chords.pending is None and not plugin.run.called
    assert not plugin.writes


def test_ctrl_k_keeps_local_delete_where_qt_defines_it(desktop, qtbot):
    """系统把 Ctrl+K 定义为本地删除时保留编辑动作，其他平台进入显式等待。"""
    h = desktop
    plugin = h.install("platform", lambda p: p.commands.register(
        "action", title="文档", handler=Mock(), default_bindings=("Ctrl+K, Ctrl+F",)))
    h.open(plugin)
    plugin.page.setText("abc")
    plugin.page.setCursorPosition(1)
    local = QKeySequence("Ctrl+K") in QKeySequence.keyBindings(QKeySequence.StandardKey.DeleteEndOfLine)
    qtbot.keyClick(plugin.page, Qt.Key.Key_K, _CTRL)
    if local:
        assert h.service.chords.pending is None
        assert plugin.page.text() == "a"
    else:
        assert h.service.chords.pending and plugin.page.text() == "abc"
