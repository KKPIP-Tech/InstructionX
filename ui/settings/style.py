"""设置窗口独有的 UIKit 主题样式，选择器仅作用于具名控件。"""

from InstructionX_UIKit import T

from .common import CARD_RADIUS


def settings_style() -> str:
    """按当前主题返回窗口、导航、标题和卡片样式。"""
    return f"""
        QDialog#settings, QWidget#settingsBody, QWidget#settingsPages {{
            background-color: {T("color.bg.base")};
        }}
        QWidget#settingsRail {{
            background-color: {T("color.bg.subtle")};
            border-right: 1px solid {T("color.border.subtle")};
        }}
        QPushButton#settingsCategory {{
            text-align: left; padding: 8px 10px;
            border: 1px solid transparent; border-radius: {T("radius.md")}px;
            color: {T("color.text.primary")}; background: transparent;
        }}
        QPushButton#settingsCategory:hover {{ background: {T("color.bg.muted")}; }}
        QPushButton#settingsCategory:checked {{
            background: {T("color.primary.subtle")}; color: {T("color.primary")};
            font-weight: 600;
        }}
        QPushButton#settingsCategory:focus {{ border-color: {T("color.focus")}; }}
        QLabel#settingsHeading {{ font-size: {T("font.title.lg")}px; font-weight: 700; }}
        QLabel#settingsProduct {{ font-size: {T("font.lg")}px; font-weight: 600; }}
        QLabel#settingsRowTitle {{ font-weight: 600; }}
        QFrame#settingsRow {{
            border: 1px solid {T("color.border")}; border-radius: {CARD_RADIUS}px;
            background: {T("color.bg.elevated")};
        }}
    """
