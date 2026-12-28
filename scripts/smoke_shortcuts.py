"""在独立工作目录验证主窗口按键，不加载真实插件、用户配置或在线服务。"""

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QLineEdit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ui.uikit_bootstrap  # noqa: E402, F401
from core.commands import builtins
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
            window.raise_()
            window.activateWindow()
            assert QTest.qWaitForWindowActive(window)
            yield window
            provider.set_plugin_data.assert_not_called()
        finally:
            window.hide()
            window.deleteLater()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def press_once(editor: QLineEdit, action: QAction) -> None:
    """将实际按键和一次自动重复发送给当前输入焦点，只允许一次动作。"""
    assert QTest.qWaitForWindowActive(editor.window())
    editor.setFocus()
    QApplication.processEvents()
    assert editor.hasFocus(), (action.text(), QApplication.focusWidget())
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
        assert action.shortcuts() == list(map(to_qt, command.defaults))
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
        finally:
            os.chdir(original)


if __name__ == "__main__":
    main()
