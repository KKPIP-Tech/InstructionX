"""编辑菜单进入设置后手动检查更新的入口测试。"""

from unittest.mock import patch

from ui.main_window import InstructionXMainWindow
from ui.settings import SettingsPage


def _window(qtbot):
    """创建不加载插件、不构造真实工作区的主窗口。"""
    with patch.object(InstructionXMainWindow, "_load_saved_theme"), \
            patch.object(InstructionXMainWindow, "_create_main_layout"):
        window = InstructionXMainWindow()
    qtbot.addWidget(window)
    return window


class TestUpdateMenu:
    """验证只有用户主动点击检查更新后才创建检查对话框。"""

    def test_menu_click_opens_update_dialog(self, mocker, qtbot):
        """主窗口、设置及关于页均不自动检查，点击按钮后才创建并执行弹窗。"""
        dialog_class = mocker.patch("ui.main_window.UpdateDialog")
        dialog = dialog_class.return_value
        window = _window(qtbot)

        dialog_class.assert_not_called()
        window._action_settings.trigger()
        settings = window._settings_dialog
        dialog_class.assert_not_called()
        settings.select_page(SettingsPage.ABOUT)
        button = settings.stack.currentWidget().update_button
        assert button.text()
        dialog_class.assert_not_called()
        button.click()
        dialog_class.assert_called_once_with(settings)
        dialog.exec.assert_called_once_with()
        dialog.deleteLater.assert_called_once_with()
        settings.reject()

    def test_update_started_defers_application_quit(self, mocker, qtbot):
        """外部向导启动后才调度静默退出，避免重入弹窗。"""
        window = _window(qtbot)
        timer = mocker.patch("ui.main_window.QTimer.singleShot")

        window._on_update_started("alpha-v1.2.0")

        assert window._force_quit
        timer.assert_called_once_with(0, window._quit_application)
