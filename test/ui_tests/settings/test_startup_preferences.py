"""启动显示组合、运行时恢复入口、损坏数据与失败回滚。"""

from itertools import product
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt

from core.display_preferences import (
    APP_CONFIG_PLUGIN_ID, STARTUP_FULLSCREEN, STARTUP_SKILLS_VISIBLE,
    StartupLayout, StartupPreferences,
)
from core.i18n import tr
from core.interfaces.i_data_provider import DataNamespace
from ui.settings import SettingsPage


def _set_values(store, values):
    """用独立的数据模型模拟持久层，读出失败和写入都可观测。"""
    def read(plugin, key, namespace, default):
        assert plugin == APP_CONFIG_PLUGIN_ID and namespace == DataNamespace.PRIVATE
        value = values.get(key, default)
        if isinstance(value, Exception):
            raise value
        return value

    def write(plugin, key, value, namespace, notify):
        assert plugin == APP_CONFIG_PLUGIN_ID and namespace == DataNamespace.PRIVATE
        assert notify is False
        values[key] = value

    store.get_plugin_data.side_effect = read
    store.set_plugin_data.side_effect = write


@pytest.mark.parametrize(("values", "expected"), [
    ({}, StartupLayout()),
    ({STARTUP_FULLSCREEN: "True", STARTUP_SKILLS_VISIBLE: 0}, StartupLayout()),
    ({STARTUP_FULLSCREEN: 1, STARTUP_SKILLS_VISIBLE: False}, StartupLayout(False, False)),
    ({STARTUP_FULLSCREEN: True, STARTUP_SKILLS_VISIBLE: None}, StartupLayout(True, True)),
    ({STARTUP_FULLSCREEN: OSError(), STARTUP_SKILLS_VISIBLE: False}, StartupLayout(False, False)),
    ({STARTUP_FULLSCREEN: True, STARTUP_SKILLS_VISIBLE: OSError()}, StartupLayout(True, True)),
])
def test_startup_defaults_are_independent(values, expected):
    """严格识别布尔值，单个损坏的键不能影响另一个偏好或回写默认值。"""
    store = Mock()
    _set_values(store, values)
    preferences = StartupPreferences(lambda: store)
    assert preferences.load() == expected
    store.set_plugin_data.assert_not_called()


def test_startup_rejects_unrelated_preferences_and_invalid_types():
    """不覆盖紧凑模式或传入非布尔值；存储构造失败时仍可显示主窗口。"""
    factory = Mock(side_effect=OSError("存储不可用"))
    preferences = StartupPreferences(factory)
    with pytest.raises(ValueError):
        preferences.save("skills_panel_mode", False)
    with pytest.raises(ValueError):
        preferences.save(STARTUP_FULLSCREEN, 1)
    factory.assert_not_called()
    assert preferences.load() == StartupLayout()
    assert not preferences.save(STARTUP_SKILLS_VISIBLE, False)


@pytest.mark.parametrize(("fullscreen", "skills"), product((True, False), repeat=2))
def test_startup_then_session_toggles_do_not_persist(qtbot, settings_host, fullscreen, skills):
    """四种初始状态均使用真实主窗口，后续隐藏、恢复不能覆盖会话开关。"""
    window = settings_host.window
    values = {STARTUP_FULLSCREEN: fullscreen, STARTUP_SKILLS_VISIBLE: skills}
    _set_values(settings_host.store, values)
    window.show_at_startup()
    qtbot.waitUntil(window.isVisible)
    actions = window._display_actions
    assert window.isFullScreen() == actions.full_screen.isChecked() == fullscreen
    assert window._title_bar.isVisible() != fullscreen
    assert window.skills_panel.isVisible() == actions.skills_visible.isChecked() == skills
    if fullscreen and not skills:
        assert window.work_area.get_widget().size() == window.size()
    actions.skills_visible.trigger()
    actions.full_screen.trigger()
    qtbot.waitUntil(lambda: window.isFullScreen() != fullscreen)
    window.hide()
    window.show()
    qtbot.waitUntil(window.isVisible)
    assert window.skills_panel.isVisible() != skills
    assert window.isFullScreen() != fullscreen
    settings_host.store.set_plugin_data.assert_not_called()
    if window.isFullScreen():
        window.showNormal()


def test_empty_workspace_restores_hidden_panel_by_click(qtbot, settings_host):
    """没有键盘也能从空态恢复面板，链接不改变启动设置或在插件挂载后抢占位置。"""
    window = settings_host.window
    _set_values(settings_host.store, {STARTUP_SKILLS_VISIBLE: False})
    window.show_at_startup()
    placeholder = window.work_area.work_placeholder
    qtbot.waitUntil(placeholder.isVisible)
    assert "F12" in placeholder.text()
    settings_host.languages.set_language("en")
    assert tr("main_window", "menu.edit.show_skills_panel") in placeholder.text()
    qtbot.mouseClick(placeholder, Qt.MouseButton.LeftButton, pos=placeholder.rect().center())
    qtbot.waitUntil(window.skills_panel.isVisible)
    assert placeholder.text() == tr("work_area", "placeholder")
    settings_host.store.set_plugin_data.assert_not_called()


def test_saved_choices_apply_only_on_next_startup(qtbot, settings_host):
    """设置页保存即可预览，不改变当前窗口，重新打开和第一次启动读取相同结果。"""
    window = settings_host.window
    values = {}
    _set_values(settings_host.store, values)
    window._show_settings(SettingsPage.STARTUP)
    dialog = window._settings_dialog
    page = dialog.stack.currentWidget()
    assert not page.fullscreen.isChecked() and page.skills.isChecked()
    settings_host.store.set_plugin_data.assert_not_called()
    page.skills.click()
    assert values == {STARTUP_SKILLS_VISIBLE: False}
    page.fullscreen.click()
    assert values == {STARTUP_SKILLS_VISIBLE: False, STARTUP_FULLSCREEN: True}
    assert page.preview.title_bar.isHidden() and page.preview.panel.isHidden()
    assert window._display_actions.skills_visible.isChecked()
    assert not window.isFullScreen()
    dialog.reject()
    window._show_settings(SettingsPage.STARTUP)
    page = window._settings_dialog.stack.currentWidget()
    assert page.fullscreen.isChecked() and not page.skills.isChecked()
    window._settings_dialog.reject()
    window.show_at_startup()
    qtbot.waitUntil(window.isFullScreen)
    assert window.skills_panel.isHidden()
    window.showNormal()
    assert settings_host.store.set_plugin_data.call_count == 2


@pytest.mark.parametrize(("name", "initial"), [("fullscreen", False), ("skills", True)])
def test_failed_save_rolls_switch_back_without_second_write(settings_host, mocker, name, initial):
    """保存失败时开关和预览一致，不能触发反向写入。"""
    settings_host.store.set_plugin_data.side_effect = OSError("只读")
    alert = mocker.patch("ui.settings.startup.Dialog.info")
    window = settings_host.window
    window._show_settings(SettingsPage.STARTUP)
    page = window._settings_dialog.stack.currentWidget()
    old_description = page.caption.text()
    control = getattr(page, name)
    control.click()
    assert control.isChecked() == initial
    assert page.caption.text() == old_description
    assert not page.preview.title_bar.isHidden() and not page.preview.panel.isHidden()
    settings_host.store.set_plugin_data.assert_called_once()
    alert.assert_called_once()
