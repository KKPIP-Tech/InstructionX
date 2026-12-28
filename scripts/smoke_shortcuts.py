"""在独立工作目录验证主窗口按键，不加载真实插件、用户配置或在线服务。"""

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ui.uikit_bootstrap  # noqa: E402, F401
from core.commands import builtins
from core.interfaces import CommandContext, CommandResult, CommandStatus
from ui.main_window import InstructionXMainWindow
from ui.shortcuts.codec import to_qt
from ui.uikit_theme import apply_uikit_theme


@contextmanager
def isolated_window() -> Iterator[InstructionXMainWindow]:
    """临时主窗口使用空插件目录和内存设置，禁用系统托盘及可能发起网络请求的入口。"""
    manager = MagicMock()
    manager.get_plugin_load_failures.return_value = []
    manager.get_service_health_issues.return_value = {}
    provider = MagicMock()
    provider.get_plugin_data.side_effect = lambda _id, key, ns, default: default
    with (
        patch("ui.main_window.DataProvider", return_value=provider),
        patch("ui.main_window.PluginManager", return_value=manager),
        patch("ui.main_window.TrayIconManager"),
        patch.object(InstructionXMainWindow, "_open_plugin_management_dialog"),
        patch.object(InstructionXMainWindow, "_open_llm_settings_dialog"),
    ):
        window = InstructionXMainWindow()
        try:
            window.show()
            assert QTest.qWaitForWindowExposed(window)
            window.raise_()
            window.activateWindow()
            assert QTest.qWaitForWindowActive(window)
            yield window
            provider.set_plugin_data.assert_not_called()
        finally:
            window.hide()
            window.deleteLater()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def focus_receiver(widget: QWidget) -> None:
    """等待全屏恢复后的窗口激活和焦点交接，避免向失活的控件发送事件。"""
    window = widget.window()
    assert QTest.qWaitForWindowExposed(window)
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    widget.setFocus()
    QApplication.processEvents()
    assert widget.hasFocus(), (type(widget).__name__, QApplication.focusWidget())


def press_once(editor: QLineEdit, action: QAction) -> None:
    """将实际按键和一次自动重复发送给当前输入焦点，只允许一次动作。"""
    focus_receiver(editor)
    spy = QSignalSpy(action.triggered)
    key = action.shortcut()[0]
    QTest.keyClick(editor, key.key(), key.keyboardModifiers())
    QApplication.processEvents()
    repeat = QKeyEvent(QEvent.Type.KeyPress, key.key(), key.keyboardModifiers(), "", True)
    QApplication.sendEvent(editor, repeat)
    assert spy.count() == 1, action.text()


def check_window(window: InstructionXMainWindow) -> None:
    """验证旧键在普通和全屏状态共用菜单动作，且显示状态与开关一致。"""
    editor = QLineEdit(window)
    editor.show()
    catalog = window._window_actions
    actions = catalog.actions
    for command_id, command in catalog.commands.items():
        action = actions[command_id]
        assert window.actions().count(action) == 1
        expected = () if command_id == builtins.SAVE else command.defaults
        assert action.shortcuts() == list(map(to_qt, expected))
        assert not action.autoRepeat()
    for fullscreen in (False, True):
        assert window.isFullScreen() == fullscreen
        assert window.menuBar().isVisible() != fullscreen
        for command_id in (builtins.MANAGE_PLUGINS, builtins.PROVIDERS, builtins.SKILLS_PANEL):
            press_once(editor, actions[command_id])
        assert window.skills_panel.isVisible() == fullscreen
        assert actions[builtins.SKILLS_PANEL].isChecked() == fullscreen
        press_once(editor, actions[builtins.FULL_SCREEN])
        assert actions[builtins.FULL_SCREEN].isChecked() != fullscreen
    assert not window.isFullScreen() and window.skills_panel.isVisible()
    assert window._open_plugin_management_dialog.call_count == 2
    assert window._open_llm_settings_dialog.call_count == 2
    print("PASS T01")


class SavePage:
    """不缓存根的假插件。用调用计数验证按键、菜单和完全解绑。"""

    plugin_id = "local-smoke"
    plugin_name = "临时工作区"

    def __init__(self) -> None:
        self.calls = 0
        self.roots = 0

    def get_widget(self, parent: QWidget) -> QLineEdit:
        """模拟无缓存的插件入口，返回新输入框。"""
        self.roots += 1
        self.editor = QLineEdit(parent)
        return self.editor

    def save(self, context: CommandContext) -> CommandResult:
        """证明处理器拿到当前输入框，不重新创建根。"""
        assert context.root is self.editor
        self.calls += 1
        return CommandResult(CommandStatus.NO_CHANGES)


def check_save(window: InstructionXMainWindow) -> None:
    """验证只向已挂载目标派发，切页后宿主立即交还标准键。"""
    host = window._shortcuts
    page = SavePage()
    run = Mock(return_value=CommandResult(CommandStatus.SUCCESS))
    with host.registry.loading(page.plugin_id) as batch:
        batch.commands.provide_save(page.save)
        batch.commands.register("export", title="导出", handler=run,
                                default_bindings=("Ctrl+S", "F11", "F8", "Ctrl+K, Ctrl+F"))
        batch.publish(page)
    assert not host.menu.save.shortcuts()
    window._on_skill_clicked(page)
    press_once(page.editor, host.menu.save)
    host.menu.save.trigger()
    assert page.calls == 2 and page.roots == 1
    action, = host.menu.operations.actions()
    assert [s.toString() for s in action.shortcuts()] == ["F8"]
    press_once(page.editor, action)
    action.trigger()
    assert run.call_count == 2 and page.calls == 2
    check_chord(window, run)
    assert page.calls == 2
    window.work_area.clear()
    assert not host.menu.save.isEnabled() and not host.menu.save.shortcuts()
    assert not host.menu.operations.actions()
    host.registry.clear()
    print("PASS workspace.save and plugin commands")


def check_chord(window: InstructionXMainWindow, run: Mock) -> None:
    """用导航按钮测试连续键，避免 Linux 文本控件本地 Ctrl+K 与宿主竞争。"""
    initial = run.call_count
    button = QPushButton("导航", window.skills_panel)
    button.show()
    focus_receiver(button)
    control = Qt.KeyboardModifier.ControlModifier
    chords = window._shortcuts.chords
    QTest.keyClick(button, Qt.Key.Key_K, control)
    assert chords.pending and chords.hint.isVisible() and run.call_count == initial
    QTest.keyClick(button, Qt.Key.Key_F, control)
    assert not chords.pending and run.call_count == initial + 1
    QTest.keyClick(button, Qt.Key.Key_K, control)
    QTest.keyClick(button, Qt.Key.Key_S, control)
    assert not chords.pending and run.call_count == initial + 1
    button.deleteLater()
    print("PASS chords and mismatch")


def main() -> None:
    """使用真实桌面会话和隔离工作目录执行无网验证，异常时返回非零退出码。"""
    temp = ROOT / "temp"
    temp.mkdir(exist_ok=True)
    original = Path.cwd()
    with TemporaryDirectory(dir=temp) as work:
        try:
            os.chdir(work)
            app = QApplication.instance() or QApplication(sys.argv)
            apply_uikit_theme(app)
            with isolated_window() as window:
                check_window(window)
                check_save(window)
        finally:
            os.chdir(original)


if __name__ == "__main__":
    main()
