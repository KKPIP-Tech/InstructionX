"""覆盖设置入口、主题同步、实时翻译与独立子窗口的生命周期。"""

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTextBrowser
from shiboken6 import isValid

from core.i18n import tr
from core.interfaces.i_data_provider import DataNamespace
from core.version import get_instructionx_version_display
from ui.settings import SettingsPage
from ui.settings.about import AboutPage
from ui.settings.appearance import AppearancePage
from ui.uikit_theme import requested_theme_mode


def test_menu_reuses_window_and_destroys_pages_on_close(qtbot, settings_host):
    """同一主窗口重复进入只产生一个设置实例，关闭后释放页面及其订阅。"""
    window = settings_host.window
    assert window._menu_edit.actions()[-1] == window._action_settings
    assert window._action_settings.text() == tr("settings", "menu")
    window._action_settings.trigger()
    dialog = window._settings_dialog
    page = dialog.stack.currentWidget()
    assert isinstance(page, AppearancePage)
    assert dialog.isVisible() and dialog.isModal()
    assert dialog.stack.count() == 1
    dialog.buttons.button(dialog.picker.findData(SettingsPage.ABOUT)).click()
    assert window._settings_dialog is dialog
    assert isinstance(dialog.stack.currentWidget(), AboutPage)
    window._action_settings.trigger()
    assert dialog.stack.currentWidget() is page
    settings_host.update.assert_not_called()
    settings_host.store.set_plugin_data.assert_not_called()
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    assert window._settings_dialog is None
    qtbot.waitUntil(lambda: not isValid(page))
    window._action_settings.trigger()
    assert window._settings_dialog is not dialog
    assert window._settings_dialog.stack.count() == 1
    assert isinstance(window._settings_dialog.stack.currentWidget(), AppearancePage)


def test_appearance_controls_keep_preferences(settings_host):
    """沿用原有键保存，跟随系统保持 auto，面板密度不改变显隐。"""
    window = settings_host.window
    window._action_settings.trigger()
    page = window._settings_dialog.stack.currentWidget()
    visible = window._display_actions.skills_visible.isChecked()
    for index, mode in ((1, "light"), (2, "dark"), (0, "auto")):
        page.theme.set_current(index)
        assert requested_theme_mode() == window._current_theme == mode
        assert page.theme.current_text() == tr("main_window", f"theme.{mode}")
        settings_host.store.set_plugin_data.assert_called_with(
            "__app_config__", "theme", mode, DataNamespace.PRIVATE, notify=False,
        )
    for index, mode in ((1, "relaxed"), (0, "compact")):
        page.density.set_current(index)
        assert window._skills_panel_mode == mode
        assert page.density.current_text() == tr("skills_panel", f"mode.{mode}")
        assert window.skills_panel.display_mode == mode
        settings_host.store.set_plugin_data.assert_called_with(
            "__app_config__", "skills_panel_mode", mode, DataNamespace.PRIVATE, notify=False,
        )
    assert window._display_actions.skills_visible.isChecked() == visible


@pytest.mark.parametrize("code", ["en", "fr", "ru"])
def test_live_language_keeps_choices_and_narrow_navigation(qtbot, settings_host, code):
    """改变语言时保留选择、页面及插件独立设置，紧凑导航能切回宽屏。"""
    window = settings_host.window
    window._action_settings.trigger()
    dialog = window._settings_dialog
    dialog.select_page(SettingsPage.ABOUT)
    about = dialog.stack.currentWidget()
    dialog.select_page(SettingsPage.APPEARANCE)
    page = dialog.stack.currentWidget()
    page.density.set_current(1)
    settings_host.store.reset_mock()
    dialog.resize(550, 410)
    qtbot.waitUntil(dialog.picker.isVisible)
    page.language.setCurrentIndex(page.language.findData(code))
    assert settings_host.languages.current_language() == code
    assert window.menuBar().actions() == [window._menu_edit.menuAction()]
    assert window._menu_edit.title() == tr("main_window", "menu.edit")
    assert window._display_actions.full_screen.text() == tr("main_window", "menu.edit.full_screen")
    assert window._display_actions.skills_visible.text() == tr("main_window", "menu.edit.show_skills_panel")
    assert window._action_llm_settings.text() == tr("settings", "providers")
    assert window._action_settings.text() == tr("settings", "menu")
    assert dialog.windowTitle() == tr("settings", "title")
    assert page.heading.text() == tr("settings", "appearance")
    assert about.update_button.text() == tr("dialog_update", "title")
    assert page.density.current() == 1
    assert dialog.picker.currentData() is SettingsPage.APPEARANCE
    settings_host.store.set_plugin_data.assert_not_called()
    dialog.picker.activated.emit(dialog.picker.findData(SettingsPage.ABOUT))
    assert dialog.stack.currentWidget() is about
    dialog.resize(1050, 670)
    qtbot.waitUntil(dialog.rail.isVisible)
    assert not dialog.picker.isVisible()
    assert dialog.buttons.checkedButton().text() == tr("dialog_about", "window.title")


def test_manual_actions_are_scoped_to_settings(settings_host, mocker):
    """只有点击更新才创建联网弹窗，许可和字体使用正确的模态父窗口。"""
    window = settings_host.window
    fonts = mocker.patch("ui.main_window.FontManagerDialog")
    components = mocker.patch("ui.main_window.LicenseDialog")
    window._action_settings.trigger()
    dialog = window._settings_dialog
    dialog.stack.currentWidget().fonts.click()
    fonts.assert_called_once_with(dialog)
    fonts.return_value.exec.assert_called_once_with()
    dialog.select_page(SettingsPage.ABOUT)
    about = dialog.stack.currentWidget()
    assert about.version.text() == get_instructionx_version_display()
    about.components_button.click()
    components.assert_called_once_with(dialog)
    components.return_value.exec.assert_called_once_with()
    settings_host.update.assert_not_called()
    about.update_button.click()
    settings_host.update.assert_called_once_with(dialog)
    settings_host.update.return_value.exec.assert_called_once_with()


def test_license_uses_local_files_and_reports_failure(settings_host, mocker, tmp_path):
    """框架许可证完整显示；缺失时给出可见提示且不影响手动更新入口。"""
    window = settings_host.window
    window._action_settings.trigger()
    window._settings_dialog.select_page(SettingsPage.ABOUT)
    about = window._settings_dialog.stack.currentWidget()
    mocker.patch("ui.settings.about.QDialog.exec", return_value=0)
    about.license_button.click()
    root = Path(__file__).resolve().parents[3]
    assert about.findChild(QTextBrowser).toPlainText() == (root / "LICENSE").read_text(encoding="utf-8")
    info = mocker.patch("ui.settings.about.Dialog.info")
    mocker.patch("ui.settings.about._LICENSE", tmp_path / "missing")
    about.license_button.click()
    info.assert_called_once()
    settings_host.update.assert_not_called()


def test_failed_preference_save_keeps_current_view(settings_host, mocker):
    """外观仍在本次会话生效，写入失败不能显示为成功。"""
    warning = mocker.patch("ui.main_window.Dialog.info")
    window = settings_host.window
    window._action_settings.trigger()
    page = window._settings_dialog.stack.currentWidget()
    settings_host.store.set_plugin_data.side_effect = OSError("只读目录")
    page.density.set_current(1)
    assert window._skills_panel_mode == "relaxed"
    warning.assert_called_once_with(
        window._settings_dialog, tr("common", "warning"), tr("settings", "unsaved"),
    )
