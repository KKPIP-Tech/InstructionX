"""T11–T15 连续键只有一个入口，续键不能跨目标、吞掉本地输入或重复派发。"""

from unittest.mock import Mock

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QInputMethodEvent, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QPlainTextEdit, QPushButton

from InstructionX_UIKit.code_editor import CodeEditor
from core.commands.builtins import PROVIDERS
from core.commands.preferences import EXTENDED_WAIT_MS
from core.interfaces import CommandResult, CommandStatus
from ui.settings import SettingsPage
from ui.shortcuts.codec import native, parse


_CTRL = Qt.KeyboardModifier.ControlModifier
_FIRST = Qt.Key.Key_K
_LAST = Qt.Key.Key_F
_KEY = "plugin/combo/format"
_LINE_DELETE = QKeySequence.StandardKey.DeleteEndOfLine


def _declare(plugin):
    plugin.format = Mock(return_value=CommandResult(CommandStatus.SUCCESS))
    plugin.comment = Mock(return_value=CommandResult(CommandStatus.SUCCESS))
    plugin.enabled = Mock(return_value=True)
    plugin.commands.register("format", title="格式化", handler=plugin.format,
                             default_bindings=("Ctrl+K, Ctrl+F", "F7, Ctrl+F"),
                             enabled_when=plugin.enabled)
    plugin.commands.register("comment", title="注释", handler=plugin.comment,
                             default_bindings=("Ctrl+K, Ctrl+C", "F8"))


@pytest.fixture
def combo(desktop, qtbot):
    """前缀测试定位真实技能按钮，避免 Linux 文本控件占用 Ctrl+K。"""
    h = desktop
    h.plugin = h.install("combo", _declare)
    h.open(h.plugin)
    h.chords = h.service.chords
    h.button = QPushButton("导航", h.window.skills_panel)
    h.button.show()
    h.button.setFocus()
    qtbot.waitUntil(h.button.hasFocus)
    yield h


def _begin(h, qtbot):
    qtbot.keyClick(h.button, _FIRST, _CTRL)
    assert h.chords.pending and h.chords.hint.isVisible()
    assert h.button.hasFocus()
    return h.chords.pending


def test_shared_prefix_uses_one_entry_and_rechecks_handler(combo, qtbot):
    """共享首段时不触发单键。复核失败无执行，菜单显式点击与键盘使用同一目标。"""
    h = combo
    action = h.service.actions.actions[_KEY]
    assert not action.shortcuts()
    assert action.text().endswith("\t" + native(parse("Ctrl+K, Ctrl+F")))
    _begin(h, qtbot)
    for key in ("Ctrl+F", "Ctrl+C"):
        assert native(parse(key)) in h.chords.hint.text()
    assert not h.plugin.format.called and not h.plugin.comment.called
    qtbot.keyClick(h.button, _LAST, _CTRL)
    assert h.plugin.format.call_count == 1 and h.chords.pending is None
    assert not h.chords.hint.isVisible()
    _begin(h, qtbot)
    qtbot.keyClick(h.button, Qt.Key.Key_C, _CTRL)
    assert h.plugin.comment.call_count == 1
    _begin(h, qtbot)
    h.plugin.enabled.return_value = False
    qtbot.keyClick(h.button, _LAST, _CTRL)
    assert h.plugin.format.call_count == 1
    h.plugin.commands.invalidate()
    _begin(h, qtbot)
    assert native(parse("Ctrl+F")) not in h.chords.hint.text()
    qtbot.keyClick(h.button, Qt.Key.Key_Escape)
    h.plugin.enabled.return_value = True
    h.plugin.commands.invalidate()
    action.trigger()
    assert h.plugin.format.call_count == 2 and not h.plugin.writes


@pytest.mark.parametrize("other", [Qt.Key.Key_S, Qt.Key.Key_L, Qt.Key.Key_P, _FIRST])
def test_other_managed_key_cancels_without_running_it(combo, qtbot, other, mocker):
    """当前等待被意外受管键打断时，不执行保存、打开窗口或另起一轮。"""
    h = combo
    manager = mocker.patch("ui.main_window.PluginManagementDialog")
    _begin(h, qtbot)
    qtbot.keyClick(h.button, other, _CTRL)
    assert h.chords.pending is None and h.chords.hint.isVisible()
    assert not h.plugin.writes and not h.plugin.format.called and not h.plugin.comment.called
    assert not manager.called and h.window._settings_dialog is None
    h.press()
    assert len(h.plugin.writes) == 1


def test_escape_repeat_modifiers_and_old_timer_are_isolated(combo, qtbot, qapp):
    """单独修饰键与长按不推进，过期回调不能结束新等待。"""
    h = combo
    old = _begin(h, qtbot)
    qtbot.keyClick(h.button, Qt.Key.Key_Escape)
    assert not h.chords.pending and not h.chords.hint.isVisible()
    later = _begin(h, qtbot)
    h.chords._expire(old.serial)
    qtbot.keyClick(h.button, Qt.Key.Key_Shift)
    for key in (_FIRST, _LAST, Qt.Key.Key_S):
        for kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            qapp.sendEvent(h.button, QKeyEvent(kind, key, _CTRL, "", True))
    assert h.chords.pending is later
    assert not h.plugin.format.called and not h.plugin.writes
    qtbot.keyClick(h.button, _LAST, _CTRL)
    assert h.plugin.format.call_count == 1
    qapp.sendEvent(h.button, QKeyEvent(QEvent.Type.KeyPress, _FIRST, _CTRL, "", True))
    assert h.chords.pending is None


def test_real_timeout_and_custom_duration(combo, qtbot):
    """等待默认 1.5 秒超时后不能补发；新草稿可把后续等待延长至 3 秒。"""
    h = combo
    _begin(h, qtbot)
    qtbot.waitUntil(lambda: not h.chords.pending, timeout=3000)
    qtbot.keyClick(h.button, _LAST, _CTRL)
    assert not h.plugin.format.called
    draft = h.service.configuration.draft()
    draft.wait_ms = EXTENDED_WAIT_MS
    h.service.apply(draft)
    _begin(h, qtbot)
    assert h.chords._timer.interval() == EXTENDED_WAIT_MS
    qtbot.keyClick(h.button, _LAST, _CTRL)
    assert h.plugin.format.call_count == 1


@pytest.mark.parametrize("cause", ["focus", "page", "clear", "reload", "edit", "settings",
                                    "popup", "modal", "tray", "revoke", "exit"])
def test_waiting_cannot_cross_lifecycle_boundaries(combo, qtbot, cause):
    """变更本身立即撤销，不能等到新的第二段抵达才发现目标已变。"""
    h = combo
    _begin(h, qtbot)
    transient = None
    if cause == "modal":
        transient = QDialog(h.window)
        transient.open()
    elif cause == "popup":
        transient = QMenu(h.window)
        transient.addAction("其他")
        transient.popup(h.button.mapToGlobal(h.button.rect().center()))
    elif cause == "edit":
        draft = h.service.configuration.draft()
        draft.remove(PROVIDERS)
        h.service.apply(draft)
    else:
        _change(h, cause)
    try:
        qtbot.waitUntil(lambda: h.chords.pending is None, timeout=850)
        assert not h.chords.hint.isVisible()
        if QApplication.focusWidget() is not None:
            qtbot.keyClick(QApplication.focusWidget(), _LAST, _CTRL)
        assert not h.plugin.format.called
        if cause == "reload":
            assert not h.next.format.called
    finally:
        if transient is not None:
            transient.close()


def _change(h, cause):
    def reload():
        h.service.registry.revoke("combo", h.plugin)
        h.next = h.install("combo", _declare)
        h.open(h.next)

    changes = {
        "focus": h.plugin.page.setFocus,
        "page": lambda: h.open(h.b),
        "clear": h.window.work_area.clear_keep_highlight,
        "reload": reload,
        "settings": lambda: h.window._show_settings(SettingsPage.SHORTCUTS),
        "revoke": lambda: h.service.registry.revoke("combo", h.plugin),
        "tray": h.window.hide,
        "exit": h.window.prepare_shutdown,
    }
    changes[cause]()


def test_ordinary_text_and_ime_enter_original_editor_once(combo, qtbot, qapp):
    """未命中的普通文字进入原控件一次，输入法开始合成时立即取消等待。"""
    h = combo
    editor = h.plugin.page
    editor.setFocus()
    qtbot.keyClick(editor, Qt.Key.Key_F7)
    assert h.chords.pending
    qtbot.keyClick(editor, Qt.Key.Key_A)
    assert editor.text() == "a" and not h.chords.pending
    qtbot.keyClick(editor, Qt.Key.Key_F7)
    qapp.sendEvent(editor, QInputMethodEvent("拼音", []))
    assert not h.chords.pending
    qtbot.keyClick(editor, Qt.Key.Key_F7)
    assert not h.chords.pending
    qapp.sendEvent(editor, QInputMethodEvent())
    qtbot.keyClick(editor, Qt.Key.Key_F7)
    qtbot.keyClick(editor, _LAST, _CTRL)
    assert h.plugin.format.call_count == 1


def test_explicit_chord_and_local_editor_interruption(combo, qtbot, mocker):
    """有效等待中 Ctrl+F 是续键。中途本地 Ctrl+H 或普通文字均解除等待，不合成重发。"""
    h = combo
    editor = CodeEditor(h.plugin.page)
    editor.show()
    text = editor.findChild(QPlainTextEdit)
    text.setFocus()
    qtbot.waitUntil(text.hasFocus)
    find = mocker.spy(editor, "open_find_bar")
    local = QKeySequence("Ctrl+K") in QKeySequence.keyBindings(_LINE_DELETE)
    qtbot.keyClick(text, _FIRST, _CTRL)
    assert bool(h.chords.pending) != local
    if local:
        qtbot.keyClick(text, Qt.Key.Key_F7)
    qtbot.keyClick(text, Qt.Key.Key_H, _CTRL)
    find.assert_called_once_with(True)
    assert not h.chords.pending
    editor.close_find_bar()
    text.setFocus()
    qtbot.keyClick(text, _LAST, _CTRL)
    find.assert_called_with(False)
    assert find.call_count == 2 and not h.plugin.format.called
    editor.close_find_bar()
    text.setFocus()
    qtbot.keyClick(text, Qt.Key.Key_F7)
    qtbot.keyClick(text, _LAST, _CTRL)
    assert h.plugin.format.call_count == 1 and find.call_count == 2
