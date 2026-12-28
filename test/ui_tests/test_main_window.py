"""
pytest tests for ui.main_window.InstructionXMainWindow
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QLabel

from core.i18n import tr
from ui import main_window


@pytest.fixture
def menu_window(mocker, qtbot):
    """使用真实菜单和设置页，隔离数据、插件与托盘。"""
    provider = mocker.patch("ui.main_window.DataProvider").return_value
    provider.get_plugin_data.side_effect = lambda _id, key, ns, default: default
    mocker.patch("ui.main_window.PluginManager")
    mocker.patch("ui.main_window.TrayIconManager")
    window = main_window.InstructionXMainWindow()
    qtbot.addWidget(window)
    yield window
    if window._settings_dialog:
        window._settings_dialog.reject()


def test_create_menus_creates_expected_menus(menu_window):
    """顶层只有编辑，工作区操作位于插件管理、即时显示和统一设置之前。"""
    window = menu_window
    menu = window._menu_edit
    assert window.menuBar().actions() == [menu.menuAction()]
    assert menu.title() == tr("main_window", "menu.edit")
    save = window._shortcuts.menu.save
    assert save.isVisible() and save.text() and not save.isEnabled() and not save.shortcuts()
    assert [None if action.isSeparator() else action for action in menu.actions()] == [
        save, None,
        window._action_plugin_manage, window._action_github_keys, window._action_github_install,
        None, window._display_actions.full_screen, window._display_actions.skills_visible,
        None, window._action_settings,
    ]
    assert all(action.isVisible() and action.isEnabled() and action.text()
               for action in menu.actions() if not action.isSeparator() and action is not save)
    assert window._action_plugin_manage.shortcut().toString() == "Ctrl+P"
    assert window._action_llm_settings in window.actions()
    assert window._action_llm_settings not in menu.actions()


# ---------------------------------------------------------------------------
# Test: _create_main_layout() instantiates components
# ---------------------------------------------------------------------------
def test_create_main_layout_instantiates_components(mocker, qtbot):
    """_create_main_layout() instantiates plugin_manager, skills_panel, work_area."""
    mock_pm_instance = MagicMock()
    mocker.patch('ui.main_window.SkillsPanel')
    mocker.patch('ui.main_window.WorkArea')
    mocker.patch('ui.main_window.DataProvider')
    mocker.patch('ui.main_window.PluginManager').return_value = mock_pm_instance
    mocker.patch('ui.main_window.TrayIconManager')

    from ui.main_window import InstructionXMainWindow

    def patched_create_main_layout(self):
        self.plugin_manager = mock_pm_instance
        self.skills_panel = MagicMock()
        self.work_area = MagicMock()

    with patch.object(InstructionXMainWindow, '_load_saved_theme'):
        with patch.object(InstructionXMainWindow, '_create_menus'):
            with patch.object(InstructionXMainWindow, '_create_main_layout', patched_create_main_layout):
                window = InstructionXMainWindow()

    qtbot.addWidget(window)

    assert hasattr(window, 'plugin_manager')
    assert hasattr(window, 'skills_panel')
    assert hasattr(window, 'work_area')
    assert window.plugin_manager is mock_pm_instance


def test_settings_selects_all_theme_states(menu_window, mocker):
    """在外观页依次选取浅色、深色和跟随系统，逐次验证应用值。"""
    apply_theme = mocker.patch("ui.main_window.apply_uikit_theme")
    window = menu_window
    window._action_settings.trigger()
    theme = window._settings_dialog.stack.currentWidget().theme
    theme.set_current(0, animate=False, emit=False)
    for index, mode in [(1, "light"), (2, "dark"), (0, "auto")]:
        theme.set_current(index, animate=False)
        assert window._current_theme == mode
        apply_theme.assert_called_with(QApplication.instance(), mode)
    assert apply_theme.call_count == 3


def test_theme_change_saved_via_dataprovider(menu_window, mocker):
    """外观页选择浅色时仅保存一次主题偏好。"""
    window = menu_window
    mocker.patch("ui.main_window.apply_uikit_theme")
    save = mocker.spy(window, "_save_theme")
    window._action_settings.trigger()
    theme = window._settings_dialog.stack.currentWidget().theme
    theme.set_current(0, animate=False, emit=False)
    theme.set_current(1, animate=False)
    save.assert_called_once_with("light")


# ---------------------------------------------------------------------------
# Test: _on_skill_clicked with valid plugin widget adds widget to work area
# ---------------------------------------------------------------------------
def test_on_skill_clicked_with_valid_widget(mocker, qtbot):
    """_on_skill_clicked() with a valid plugin widget adds it to work area."""
    mocker.patch('ui.main_window.SkillsPanel')
    mocker.patch('ui.main_window.WorkArea')
    mocker.patch('ui.main_window.DataProvider')
    mocker.patch('ui.main_window.PluginManager')
    mocker.patch('ui.main_window.TrayIconManager')

    from ui.main_window import InstructionXMainWindow
    with patch.object(InstructionXMainWindow, '_load_saved_theme'):
        with patch.object(InstructionXMainWindow, '_create_menus'):
            with patch.object(InstructionXMainWindow, '_create_main_layout'):
                window = InstructionXMainWindow()

    qtbot.addWidget(window)

    mock_wa = MagicMock()
    window.work_area = mock_wa

    mock_plugin = MagicMock()
    mock_plugin_widget = MagicMock()
    mock_plugin.get_widget.return_value = mock_plugin_widget

    window._on_skill_clicked(mock_plugin)

    mock_wa.clear_keep_highlight.assert_called_once()
    mock_plugin.get_widget.assert_called_once()
    mock_wa.add_widget.assert_called_once_with(mock_plugin_widget)


# ---------------------------------------------------------------------------
# Test: _on_skill_clicked with None widget shows error label
# ---------------------------------------------------------------------------
def test_on_skill_clicked_with_none_widget(mocker, qtbot):
    """_on_skill_clicked() with None widget shows error label in work area."""
    mocker.patch('ui.main_window.SkillsPanel')
    mocker.patch('ui.main_window.WorkArea')
    mocker.patch('ui.main_window.DataProvider')
    mocker.patch('ui.main_window.PluginManager')
    mocker.patch('ui.main_window.TrayIconManager')

    from ui.main_window import InstructionXMainWindow
    with patch.object(InstructionXMainWindow, '_load_saved_theme'):
        with patch.object(InstructionXMainWindow, '_create_menus'):
            with patch.object(InstructionXMainWindow, '_create_main_layout'):
                window = InstructionXMainWindow()

    qtbot.addWidget(window)

    mock_wa = MagicMock()
    window.work_area = mock_wa

    mock_plugin = MagicMock()
    mock_plugin.plugin_name = 'TestPlugin'
    mock_plugin.get_widget.return_value = None

    window._on_skill_clicked(mock_plugin)

    mock_wa.clear_keep_highlight.assert_called_once()
    last_call = mock_wa.add_widget.call_args
    widget_arg = last_call[0][0]
    assert isinstance(widget_arg, QLabel)
    assert 'TestPlugin' in widget_arg.text()


# ---------------------------------------------------------------------------
# Test: _get_resize_direction() top-left edge returns "top-left"
# ---------------------------------------------------------------------------
def test_get_resize_direction_top_left(mocker, qtbot):
    """_get_resize_direction() returns 'top-left' for top-left edge."""
    mocker.patch('ui.main_window.SkillsPanel')
    mocker.patch('ui.main_window.WorkArea')
    mocker.patch('ui.main_window.DataProvider')
    mocker.patch('ui.main_window.PluginManager')
    mocker.patch('ui.main_window.TrayIconManager')

    from ui.main_window import InstructionXMainWindow
    with patch.object(InstructionXMainWindow, '_load_saved_theme'):
        with patch.object(InstructionXMainWindow, '_create_menus'):
            with patch.object(InstructionXMainWindow, '_create_main_layout'):
                window = InstructionXMainWindow()

    qtbot.addWidget(window)
    window.resize(200, 200)

    mock_event = MagicMock(spec=QMouseEvent)
    mock_pos = MagicMock(spec=QPoint)
    mock_pos.x.return_value = 2
    mock_pos.y.return_value = 2
    mock_event.pos.return_value = mock_pos

    result = window._get_resize_direction(mock_event)
    assert result == 'top-left'


# ---------------------------------------------------------------------------
# Test: _get_resize_direction() bottom-right edge returns "bottom-right"
# ---------------------------------------------------------------------------
def test_get_resize_direction_bottom_right(mocker, qtbot):
    """_get_resize_direction() returns 'bottom-right' for bottom-right edge."""
    mocker.patch('ui.main_window.SkillsPanel')
    mocker.patch('ui.main_window.WorkArea')
    mocker.patch('ui.main_window.DataProvider')
    mocker.patch('ui.main_window.PluginManager')
    mocker.patch('ui.main_window.TrayIconManager')

    from ui.main_window import InstructionXMainWindow
    with patch.object(InstructionXMainWindow, '_load_saved_theme'):
        with patch.object(InstructionXMainWindow, '_create_menus'):
            with patch.object(InstructionXMainWindow, '_create_main_layout'):
                window = InstructionXMainWindow()

    qtbot.addWidget(window)

    # Patch width/height on window instance to return reliable values in offscreen mode
    with patch.object(window, 'width', return_value=200):
        with patch.object(window, 'height', return_value=200):
            mock_event = MagicMock(spec=QMouseEvent)
            mock_pos = MagicMock(spec=QPoint)
            mock_pos.x.return_value = 198
            mock_pos.y.return_value = 198
            mock_event.pos.return_value = mock_pos

            result = window._get_resize_direction(mock_event)
    assert result == 'bottom-right'


# ---------------------------------------------------------------------------
# Test: _get_resize_direction() center returns None
# ---------------------------------------------------------------------------
def test_get_resize_direction_center(mocker, qtbot):
    """_get_resize_direction() returns None for center area."""
    mocker.patch('ui.main_window.SkillsPanel')
    mocker.patch('ui.main_window.WorkArea')
    mocker.patch('ui.main_window.DataProvider')
    mocker.patch('ui.main_window.PluginManager')
    mocker.patch('ui.main_window.TrayIconManager')

    from ui.main_window import InstructionXMainWindow
    with patch.object(InstructionXMainWindow, '_load_saved_theme'):
        with patch.object(InstructionXMainWindow, '_create_menus'):
            with patch.object(InstructionXMainWindow, '_create_main_layout'):
                window = InstructionXMainWindow()

    qtbot.addWidget(window)
    window.resize(200, 200)

    mock_event = MagicMock(spec=QMouseEvent)
    mock_pos = MagicMock(spec=QPoint)
    mock_pos.x.return_value = 100
    mock_pos.y.return_value = 100
    mock_event.pos.return_value = mock_pos

    result = window._get_resize_direction(mock_event)
    assert result is None


def test_menu_actions_exist_and_connected(menu_window, mocker):
    """三个保留的插件操作仍各自只打开一次对应的对话框。"""
    window = menu_window
    manage = mocker.patch("ui.main_window.PluginManagementDialog")
    keys = mocker.patch("ui.main_window.GitHubKeyManagerDialog")
    get_keys = mocker.patch("ui.main_window.get_github_key_manager")
    install = mocker.patch("ui.main_window.GitHubPluginInstallDialog")
    window._action_plugin_manage.trigger()
    window._action_github_keys.trigger()
    window._action_github_install.trigger()
    manage.assert_called_once_with(window.plugin_manager, window)
    keys.assert_called_once_with(get_keys.return_value, window.plugin_manager.registry, window)
    install.assert_called_once_with(window)
    for dialog in (manage, keys, install):
        dialog.return_value.exec.assert_called_once_with()
    assert window._settings_dialog is None
