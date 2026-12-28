"""使用真实 Qt 窗口和菜单，不读写用户的插件、托盘或个人偏好。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.i18n import get_language_manager
from core.i18n.settings_store import I18nSettingsStore
from ui.main_window import InstructionXMainWindow
from ui.uikit_theme import apply_uikit_theme, requested_theme_mode


@pytest.fixture
def settings_host(qapp, qtbot, mocker, tmp_path):
    """启动框架窗口，保留真实设置、工作区和主题连接，持久层由测试独占。"""
    manager = get_language_manager()
    old_language = manager.current_language()
    old_theme = requested_theme_mode()
    mocker.patch.object(manager, "_store", I18nSettingsStore(tmp_path))
    manager.set_language("zh")
    store = MagicMock()
    store.get_plugin_data.side_effect = lambda _id, key, namespace, default: default
    mocker.patch("ui.main_window.DataProvider", return_value=store)
    plugins = mocker.patch("ui.main_window.PluginManager").return_value
    plugins.get_plugin_load_failures.return_value = []
    plugins.get_service_health_issues.return_value = {}
    mocker.patch("ui.main_window.TrayIconManager")
    update = mocker.patch("ui.main_window.UpdateDialog")
    window = InstructionXMainWindow()
    qtbot.addWidget(window)
    yield SimpleNamespace(window=window, store=store, update=update, languages=manager)
    if window._settings_dialog is not None:
        window._settings_dialog.reject()
    window.hide()
    manager.set_language(old_language)
    if requested_theme_mode() != old_theme:
        apply_uikit_theme(qapp, old_theme)
