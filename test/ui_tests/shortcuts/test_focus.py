"""T14、T23 焦点局部操作、输入法和插件的原生子视图。"""

from unittest.mock import Mock

import pytest
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QInputMethodEvent, QKeySequence, QShortcut, QShortcutEvent
from PySide6.QtWidgets import QKeySequenceEdit, QLineEdit, QPlainTextEdit

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph
from InstructionX_UIKit.code_editor import CodeEditor
from core.commands.builtins import MANAGE_PLUGINS
from core.interfaces import CommandResult, CommandStatus


_CTRL = Qt.KeyboardModifier.ControlModifier


def _activate(child, qtbot):
    child.resize(420, 220)
    child.show()
    child.setFocus()
    qtbot.waitUntil(child.hasFocus)


def _declare(plugin):
    plugin.run = Mock(return_value=CommandResult(CommandStatus.SUCCESS))
    plugin.commands.register("local", title="测试命令", handler=plugin.run, default_bindings=("Ctrl+H", "F8"))


def test_preedit_before_first_key_and_focus_move(desktop, qtbot, qapp):
    """输入法预编辑暂停主窗口，合成完成或焦点切换后恢复。"""
    h = desktop
    h.open(h.a)
    target = h.a.page
    qapp.sendEvent(target, QInputMethodEvent("拼", []))
    assert not h.service.actions.routes and not h.service.menu.save.shortcuts()
    h.press()
    assert not h.a.writes
    qapp.sendEvent(target, QInputMethodEvent())
    h.press()
    assert len(h.a.writes) == 1
    qapp.sendEvent(target, QInputMethodEvent("候选", []))
    second = QLineEdit(target)
    _activate(second, qtbot)
    h.press()
    assert len(h.a.writes) == 2


@pytest.mark.parametrize("kind", ["password", "echo_on_edit", "hidden", "recorder", "native", "sensitive"])
def test_private_and_native_children_keep_local_input(desktop, qtbot, kind):
    """焦点进入密码和 Qt 录制控件或原生子视图时，窗口键在 Qt 匹配前就已让出。"""
    h = desktop
    h.open(h.a)
    control = QKeySequenceEdit(h.a.page) if kind == "recorder" else QLineEdit(h.a.page)
    if kind == "native":
        control.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        control.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
    elif kind == "sensitive":
        control.setInputMethodHints(Qt.InputMethodHint.ImhSensitiveData)
    elif kind != "recorder":
        control.setEchoMode({"password": QLineEdit.Password, "echo_on_edit": QLineEdit.PasswordEchoOnEdit,
                             "hidden": QLineEdit.NoEcho}[kind])
    control.show()
    child = control.findChild(QLineEdit) if kind == "recorder" else control
    _activate(child, qtbot)
    assert not h.service.actions.routes and not h.service.menu.save.shortcuts()
    h.press()
    assert not h.a.writes
    h.a.page.setFocus()
    qtbot.waitUntil(h.a.page.hasFocus)
    h.press()
    assert len(h.a.writes) == 1


def test_explicit_widget_shortcut_has_priority_and_releases_after_focus(desktop, qtbot):
    """保留旧插件明确声明的局部保存，回到其他控件后恢复宿主保存。"""
    h = desktop
    h.open(h.a)
    child = QLineEdit(h.a.page)
    local = QShortcut(QKeySequence.StandardKey.Save, child)
    local.setContext(Qt.ShortcutContext.WidgetShortcut)
    fired = Mock()
    local.activated.connect(fired)
    _activate(child, qtbot)
    h.press()
    assert fired.call_count == 1 and not h.a.writes and local.isEnabled()
    h.a.page.setFocus()
    h.press()
    assert fired.call_count == 1 and len(h.a.writes) == 1


def test_qt_ambiguous_event_releases_only_that_key_and_keeps_menu(desktop, qapp):
    """显式歧义事件不猜测业务目标，只停用该键。换页再核对。"""
    h = desktop
    h.open(h.a)
    menu = h.service.menu.save
    key = QKeySequence("Ctrl+S")
    qapp.sendEvent(menu, QShortcutEvent(key, 1, True))
    assert key not in menu.shortcuts() and menu.isEnabled()
    assert not h.a.writes and h.info.call_count == 1
    assert h.service.actions.actions[MANAGE_PLUGINS].shortcuts()
    menu.trigger()
    assert len(h.a.writes) == 1
    h.open(h.b)
    assert key in h.service.menu.save.shortcuts()


def test_real_code_editor_local_replace_find_then_save(desktop, qtbot, mocker):
    """UIKit 编辑器的局部 Ctrl+H 先于自定义命令，其余按键照常走聚焦页。"""
    h = desktop
    plugin = h.install("editor", _declare)
    h.open(plugin)
    editor = CodeEditor(plugin.page)
    editor.show()
    text = editor.findChild(QPlainTextEdit)
    find = mocker.spy(editor, "open_find_bar")
    _activate(text, qtbot)
    qtbot.keyClick(text, Qt.Key.Key_H, _CTRL)
    find.assert_called_once_with(True)
    editor.close_find_bar()
    text.setFocus()
    qtbot.keyClick(text, Qt.Key.Key_F, _CTRL)
    find.assert_called_with(False)
    assert find.call_count == 2 and not plugin.run.called
    editor.close_find_bar()
    text.setFocus()
    h.press()
    qtbot.keyClick(text, Qt.Key.Key_F8)
    assert len(plugin.writes) == 1 and plugin.run.call_count == 1
    editor.set_shortcut("replace", "Ctrl+J")
    qtbot.keyClick(text, Qt.Key.Key_H, _CTRL)
    assert find.call_count == 2 and plugin.run.call_count == 2


def test_real_blueprint_undo_delete_and_save(desktop, qtbot, mocker):
    """键盘事件进入真实 UIKit 画布，删除和撤销走画布，保存走宿主。"""
    h = desktop
    h.open(h.b)
    graph = BlueprintGraph()
    canvas = BlueprintCanvas(graph, parent=h.b.page)
    delete = mocker.spy(canvas, "delete_selection")
    undo = mocker.spy(graph, "undo")
    _activate(canvas, qtbot)
    qtbot.keyClick(canvas, Qt.Key.Key_Delete)
    qtbot.keyClick(canvas, Qt.Key.Key_Z, _CTRL)
    delete.assert_called_once()
    undo.assert_called_once()
    assert not h.b.writes
    h.press()
    assert len(h.b.writes) == 1


class LocalClipboard(QObject):
    """在编辑控件收取真实复制粘贴键事件，用内存替身避免改变用户的系统剪贴板。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.events = []

    def eventFilter(self, widget, event):
        """只截获已经被派发到原控件的 KeyPress，Qt 快捷键预处理保持正常。"""
        if event.type() == QEvent.Type.KeyPress:
            for op in (QKeySequence.StandardKey.Copy, QKeySequence.StandardKey.Paste):
                if event.matches(op):
                    self.events.append(op)
                    return True
        return False


def test_clipboard_keys_delivered_to_editor_without_replay(desktop, qtbot):
    """局部焦点收到一次复制和一次粘贴，没有额外的窗口动作或人工重发。"""
    h = desktop
    h.open(h.a)
    text = QPlainTextEdit(h.a.page)
    _activate(text, qtbot)
    tracker = LocalClipboard(text)
    text.installEventFilter(tracker)
    for key in (Qt.Key.Key_C, Qt.Key.Key_V):
        qtbot.keyClick(text, key, _CTRL)
    assert tracker.events == [QKeySequence.StandardKey.Copy, QKeySequence.StandardKey.Paste]
    assert not h.a.writes
