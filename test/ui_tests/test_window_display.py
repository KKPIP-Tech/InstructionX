"""用真实主窗口和插件输入框检查显示开关，隔离持久化、托盘及插件目录。"""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QIcon, QKeyEvent, QKeySequence, QWindowStateChangeEvent
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QMenuBar, QVBoxLayout, QWidget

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


def _choose_relaxed_mode(qtbot, host):
    """在界面设置切换为宽松，确认关闭后输入焦点回到原窗口。"""
    window = host.window
    window._action_settings.trigger()
    dialog = window._settings_dialog
    qtbot.waitUntil(lambda: QApplication.activeWindow() is dialog)
    dialog.stack.currentWidget().density.set_current(1, animate=False)
    assert window.skills_panel.display_mode == "relaxed"
    dialog.reject()
    qtbot.waitUntil(window.isActiveWindow)
    qtbot.waitUntil(host.editor.hasFocus)


@pytest.mark.parametrize("mode", ["compact", "relaxed"])
def test_f12_releases_panel_space_and_restores_input(qtbot, host, mode):
    """两种模式都收回整个面板和控件间距，恢复时不替换页面或写偏好。"""
    window = host.window
    panel = window.skills_panel
    if panel.display_mode != mode:
        _choose_relaxed_mode(qtbot, host)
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
    _choose_relaxed_mode(qtbot, host)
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


# 两个开关各按两次的所有 6 种交错，逐步检查，不能只判断末尾状态。
_FULL = Qt.Key.Key_F11
_INTERLEAVINGS = ("FFPP", "FPFP", "FPPF", "PFFP", "PFPF", "PPFF")


def _assert_view(host, full, panel_visible):
    """核对窗口、标题栏、面板和插件的实际可见范围。"""
    window = host.window
    area = window.work_area.get_widget()
    assert window.isFullScreen() == full
    assert window._title_bar.isVisible() == (not full)
    assert window._title_bar.findChild(QMenuBar, "titleMenuBar").isVisible() == (not full)
    assert window.skills_panel.isVisible() == panel_visible
    assert _menu_action(window, _FULL).isChecked() == full
    assert _menu_action(window, _PANEL).isChecked() == panel_visible
    if full:
        screen = window.screen().geometry()
        assert window.geometry() == screen
        assert area.width() == screen.width()
        assert window._container_layout.contentsMargins().isNull()
        if not panel_visible:
            assert host.page.mapToGlobal(QPoint()) == screen.topLeft()
            assert host.page.size() == screen.size()
    _assert_plugin_intact(host)


@pytest.mark.parametrize("maximized", [False, True], ids=["normal", "maximized"])
@pytest.mark.parametrize("sequence", _INTERLEAVINGS)
def test_display_key_interleavings(qtbot, host, sequence, maximized):
    """每次只反转对应的开关，两个开关关闭后还原进入前的窗口状态和边距。"""
    window = host.window
    normal = window.geometry()
    if maximized:
        window.showMaximized()
        qtbot.waitUntil(window.isMaximized)
    margins = window._container_layout.contentsMargins()
    full, visible = False, True
    for key in sequence:
        qtbot.keyClick(host.editor, _FULL if key == "F" else _PANEL)
        full ^= key == "F"
        visible ^= key == "P"
        qtbot.waitUntil(lambda: _assert_view(host, full, visible))
        if not full:
            assert window.isMaximized() == maximized
            assert window._container_layout.contentsMargins() == margins
    assert host.editor.hasFocus()
    host.provider.set_plugin_data.assert_not_called()
    if maximized:
        window.showNormal()
    qtbot.waitUntil(lambda: window.geometry() == normal)


def test_fullscreen_syncs_menu_system_changes_and_tray(qtbot, host):
    """从菜单或窗口系统进入全屏，在托盘往返后仍可使用 F11 退出。"""
    window = host.window
    qtbot.keyClick(host.editor, _PANEL)
    _menu_action(window, _FULL).trigger()
    qtbot.waitUntil(lambda: _assert_view(host, True, False))
    window._tray_manager.is_tray_available.return_value = True
    window._minimize_to_tray()
    assert window.isHidden()
    window._restore_from_tray()
    qtbot.waitUntil(window.isActiveWindow)
    qtbot.waitUntil(lambda: _assert_view(host, True, False))
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(lambda: _assert_view(host, False, False))
    window.showFullScreen()
    qtbot.waitUntil(lambda: _assert_view(host, True, False))
    window.showNormal()
    qtbot.waitUntil(lambda: _assert_view(host, False, False))


def test_fullscreen_cancels_resize_and_ignores_repeat(qtbot, host):
    """进入全屏后解除拖拽，按键自动重复或子对话框不会退出全屏。"""
    window = host.window
    edge = SimpleNamespace(pos=lambda: QPoint(1, 1))
    assert window._get_resize_direction(edge) == "top-left"
    qtbot.mousePress(window, Qt.MouseButton.LeftButton, pos=edge.pos())
    assert window._resize_dir == "top-left" and window._resize_start
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(window.isFullScreen)
    assert window._get_resize_direction(edge) is None
    assert window._resize_dir is None and window._resize_start is None
    qtbot.mouseRelease(window, Qt.MouseButton.LeftButton, pos=edge.pos())
    repeat = QKeyEvent(QEvent.Type.KeyPress, _FULL, Qt.KeyboardModifier.NoModifier, "", True)
    QApplication.sendEvent(host.editor, repeat)
    qtbot.keyClick(host.editor, _FULL, Qt.KeyboardModifier.ShiftModifier)
    assert window.isFullScreen()
    dialog = QDialog(window)
    qtbot.addWidget(dialog)
    dialog.open()
    qtbot.waitUntil(dialog.isActiveWindow)
    qtbot.keyClick(dialog, _FULL)
    assert window.isFullScreen()
    dialog.reject()
    qtbot.waitUntil(window.isActiveWindow)
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(lambda: not window.isFullScreen())
    assert window._get_resize_direction(edge) == "top-left"


def test_shortcuts_stay_available_when_plugin_page_is_removed(qtbot, host):
    """插件卸载后即使标题栏、面板和输入框都不可见，也能用主窗口按键恢复。"""
    window = host.window
    qtbot.keyClick(host.editor, _FULL)
    qtbot.keyClick(host.editor, _PANEL)
    qtbot.waitUntil(lambda: _assert_view(host, True, False))
    window.plugin_manager.get_sorted_plugins.side_effect = None
    window.plugin_manager.get_sorted_plugins.return_value = []
    window.plugin_manager.get_official_plugins.return_value = []
    window.plugin_manager.get_all_plugins.return_value = []
    window._on_plugins_changed()
    assert window.work_area.work_layout.count() == 0
    assert not window.skills_panel.isVisible() and window.isFullScreen()
    qtbot.keyClick(window, _PANEL)
    qtbot.waitUntil(window.skills_panel.isVisible)
    qtbot.keyClick(window, _FULL)
    qtbot.waitUntil(window._title_bar.isVisible)
    assert not window.isFullScreen()


def test_repeated_fullscreen_event_keeps_original_margins(qtbot, host):
    """重放重复的最大化到全屏通知，确保第二次不会把零边距当作原边距。"""
    window = host.window
    window.showMaximized()
    qtbot.waitUntil(window.isMaximized)
    margins = window._container_layout.contentsMargins()
    assert not margins.isNull()
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(lambda: _assert_view(host, True, True))
    duplicate = QWindowStateChangeEvent(Qt.WindowState.WindowMaximized)
    QApplication.sendEvent(window, duplicate)
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(lambda: _assert_view(host, False, True))
    assert window.isMaximized()
    assert window._container_layout.contentsMargins() == margins


def test_menu_access_does_not_reserve_a_second_strip(qtbot, host):
    """读取公开菜单接口不能在标题栏外新建空菜单，插件四边仍与屏幕重合。"""
    window = host.window
    embedded = window._title_bar.findChild(QMenuBar, "titleMenuBar")
    assert window.menuBar() is embedded
    qtbot.keyClick(host.editor, _PANEL)
    qtbot.keyClick(host.editor, _FULL)
    assert window.menuBar() is embedded
    qtbot.waitUntil(lambda: _assert_view(host, True, False))
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(embedded.isVisible)
    assert window.menuBar() is embedded
    assert window.findChildren(QMenuBar) == [embedded]


def test_drag_works_again_after_exiting_fullscreen(qtbot, host):
    """退出全屏后重新从左上角拖动，右下角位置不变且受窗口最小尺寸约束。"""
    window = host.window
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(window.isFullScreen)
    qtbot.keyClick(host.editor, _FULL)
    qtbot.waitUntil(lambda: not window.isFullScreen())
    original = window.geometry()
    edge = QPoint(1, 1)
    qtbot.mousePress(window, Qt.MouseButton.LeftButton, pos=edge)
    try:
        target = window.mapToGlobal(edge) + QPoint(original.width(), original.height())
        window._do_resize(SimpleNamespace(globalPosition=lambda: QPointF(target)))
        assert window.size() == window.minimumSize()
        assert window.geometry().bottomRight() == original.bottomRight()
    finally:
        qtbot.mouseRelease(window, Qt.MouseButton.LeftButton, pos=edge)
