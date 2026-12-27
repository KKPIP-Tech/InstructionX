"""真实 Qt 应用中的系统主题切换、宿主附录及令牌测试。"""

import pytest

from InstructionX_UIKit import T
from InstructionX_UIKit.theme import ThemeManager
from ui.uikit_theme import apply_uikit_theme, current_theme_mode


def test_system_mode_refreshes_host_styles(qapp, monkeypatch):
    """切换请求、系统通知、插件直接改模式都不丢失标题栏和技能区样式。"""
    manager = ThemeManager.instance()
    original = manager.mode
    try:
        apply_uikit_theme(qapp, "light")
        apply_uikit_theme(qapp, "auto")
        assert manager.mode == "system"
        for mode in ("dark", "light", "dark"):
            with monkeypatch.context() as changes:
                changes.setattr(manager, "_resolve_mode", lambda app=None: mode)
                manager._on_system_scheme_changed()
                assert current_theme_mode() == mode
                assert qapp.styleSheet().count("兼容：CustomTitleBar") == 1
                assert T("color.text.primary") in qapp.styleSheet()
        manager.set_mode("light")
        assert current_theme_mode() == "light"
        assert qapp.styleSheet().count("兼容：CustomTitleBar") == 1
        manager.set_mode("system")
        assert current_theme_mode() in {"light", "dark"}
        assert qapp.styleSheet().count("兼容：CustomTitleBar") == 1
        with pytest.raises(ValueError):
            apply_uikit_theme(qapp, "invalid")
        assert manager.mode == "system"
    finally:
        apply_uikit_theme(qapp, "auto" if original == "system" else original)
