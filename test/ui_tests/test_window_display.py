"""用真实主窗口和插件输入框检查显示开关，隔离持久化、托盘及插件目录。"""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QIcon, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QVBoxLayout, QWidget

from ui.main_window import InstructionXMainWindow


_PANEL = Qt.Key.Key_F12
_ENTRY = "未保存的输入"
_OFFICIAL = "official"


@pytest.fixture
def host(qtbot, mocker):
    """仅替换外部服务，保留真实窗口、菜单、技能面板、工作区和 Qt 快捷键。"""
    page = QWidget()
    editor = QLineEdit(_ENTRY, page)
    QVBoxLayout(page).addWidget(editor)
    plugin = SimpleNamespace(
        plugin_id="display-test", plugin_name="演示插件", skill_icon=QIcon(),
        skill_description="显示选项验证", get_widget=Mock(return_value=page),
    )
    manager = MagicMock()
    manager.get_sorted_plugins.side_effect = lambda scope: (
        [("plugin", plugin)] if scope == _OFFICIAL else []
    )
    manager.get_official_plugins.return_value = [plugin]
    manager.get_thirdparty_plugins.return_value = []
    manager.get_plugin_load_failures.return_value = []
    manager.get_service_health_issues.return_value = {}
    provider = MagicMock()
    provider.get_plugin_data.side_effect = lambda _id, key, namespace, default: default
    mocker.patch("ui.main_window.DataProvider", return_value=provider)
    mocker.patch("ui.main_window.PluginManager", return_value=manager)
    mocker.patch("ui.main_window.TrayIconManager")
    window = InstructionXMainWindow()
    qtbot.addWidget(window)
    window.show()
    window.raise_()
    window.activateWindow()
    qtbot.waitUntil(window.isActiveWindow)
    window.skills_panel.official_layout.itemAt(0).widget().click()
    editor.setFocus()
    qtbot.waitUntil(editor.hasFocus)
    yield SimpleNamespace(window=window, editor=editor, page=page, provider=provider, plugin=plugin)
    window.hide()


def _menu_action(window, key):
    """按对用户展示的快捷键查找菜单，防止重复注册。"""
    action, = [item for item in window._menu_edit.actions() if item.shortcut() == QKeySequence(key)]
    assert action.text() and action.isCheckable()
    assert not action.autoRepeat()
    return action


def _assert_plugin_intact(host):
    """每次切换均保留原插件、挂载关系和输入。"""
    area = host.window.work_area.get_widget()
    assert host.page.parentWidget() is area
    assert host.page.isVisible() and host.page.geometry() == area.rect()
    assert host.editor.text() == _ENTRY
    assert host.window._active_plugin is host.plugin
    assert host.window.skills_panel._active_plugin is host.plugin
    host.plugin.get_widget.assert_called_once()
    host.window.plugin_manager.reload_plugins.assert_not_called()


@pytest.mark.parametrize("mode", ["compact", "relaxed"])
def test_f12_releases_panel_space_and_restores_input(qtbot, host, mode):
    """两种模式都收回整个面板和控件间距，恢复时不替换页面或写偏好。"""
    window = host.window
    panel = window.skills_panel
    if panel.display_mode != mode:
        window._action_skills_mode.trigger()
    area = window.work_area.get_widget()
    qtbot.waitUntil(lambda: area.y() > panel.geometry().bottom())
    original = area.geometry()
    button = panel.official_layout.itemAt(0).widget()
    host.provider.set_plugin_data.reset_mock()
    qtbot.keyClick(host.editor, _PANEL)
    assert panel.isHidden()
    qtbot.waitUntil(lambda: area.y() == window._title_bar.geometry().bottom() + 1)
    assert area.height() >= original.height() + panel.height()
    assert not window.isFullScreen() and window._title_bar.isVisible()
    assert host.editor.hasFocus()
    _assert_plugin_intact(host)
    qtbot.keyClick(host.editor, _PANEL)
    qtbot.waitUntil(lambda: panel.isVisible() and area.geometry() == original)
    assert panel.display_mode == mode
    assert panel.official_layout.itemAt(0).widget() is button
    assert host.editor.hasFocus()
    _assert_plugin_intact(host)
    host.provider.set_plugin_data.assert_not_called()


def test_f12_menu_tracks_visibility_across_refresh(qtbot, host):
    """键盘和菜单共用勾选状态，翻译与模式刷新不意外展开面板。"""
    window = host.window
    action = _menu_action(window, _PANEL)
    assert action.isChecked()
    qtbot.keyClick(host.editor, _PANEL)
    assert not action.isChecked()
    window._retranslate_ui()
    window._action_skills_mode.trigger()
    assert window.skills_panel.isHidden() and not action.isChecked()
    action.trigger()
    qtbot.waitUntil(window.skills_panel.isVisible)
    assert action.isChecked()
    _assert_plugin_intact(host)


def test_f12_ignores_modifiers_repeats_and_dialogs(qtbot, host):
    """按住、组合键和子对话框内的输入不应误操作主窗口。"""
    qtbot.keyClick(host.editor, _PANEL, Qt.KeyboardModifier.ControlModifier)
    repeat = QKeyEvent(QEvent.Type.KeyPress, _PANEL, Qt.KeyboardModifier.NoModifier, "", True)
    QApplication.sendEvent(host.editor, repeat)
    assert host.window.skills_panel.isVisible()
    dialog = QDialog(host.window)
    qtbot.addWidget(dialog)
    dialog.open()
    qtbot.waitUntil(dialog.isActiveWindow)
    qtbot.keyClick(dialog, _PANEL)
    assert host.window.skills_panel.isVisible()
    dialog.reject()
