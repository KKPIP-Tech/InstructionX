"""外观设置的持久化应可无界面调用，只有发起改动的界面负责反馈。"""

from types import SimpleNamespace

import pytest

from core.i18n import tr
from ui.main_window import InstructionXMainWindow
from ui.uikit_theme import requested_theme_mode


@pytest.mark.parametrize("setting", ["density", "theme"])
@pytest.mark.parametrize("success", [True, False])
def test_appearance_write_is_independent_of_dialog(mocker, setting, success):
    """存储函数只返回写入结果并记录错误，调用者无需创建任何 QWidget。"""
    provider = mocker.patch("ui.main_window.DataProvider").return_value
    popup = mocker.patch("ui.main_window.Dialog.info")
    if not success:
        provider.set_plugin_data.side_effect = OSError("read only")
    owner = SimpleNamespace(_skills_panel_mode="relaxed", _logger=mocker.Mock())
    if setting == "density":
        result = InstructionXMainWindow._save_skills_panel_mode(owner)
    else:
        result = InstructionXMainWindow._save_theme(owner, "dark")
    assert result is success
    assert provider.set_plugin_data.call_count == 1
    assert owner._logger.warning.call_count == int(not success)
    popup.assert_not_called()


def test_theme_ui_reports_failed_save_only_once(settings_host, mocker):
    """持久化失败时保留已应用的主题，设置页提示一次，下一次修改可正常保存。"""
    window = settings_host.window
    window._open_settings()
    dialog = window._settings_dialog
    theme = dialog.stack.currentWidget().theme
    popup = mocker.patch("ui.main_window.Dialog.info")
    settings_host.store.set_plugin_data.side_effect = [PermissionError("blocked"), None]
    first = 1 if theme.current() != 1 else 2
    theme.set_current(first, animate=False)
    assert requested_theme_mode() == window._current_theme
    assert theme.current() == first
    popup.assert_called_once_with(dialog, tr("common", "warning"), tr("settings", "unsaved"))
    theme.set_current(0, animate=False)
    assert settings_host.store.set_plugin_data.call_count == 2
    assert requested_theme_mode() == "auto"
    assert popup.call_count == 1
