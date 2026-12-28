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
    """ + _provider_style() + _shortcut_style()


def _shortcut_style() -> str:
    """键帽、录制焦点和提示只应用于设置窗口。"""
    return f"""
        QWidget#shortcutDetails {{ background: transparent; }}
        QLabel#shortcutKeys {{
            background: {T("color.bg.subtle")}; color: {T("color.text.primary")};
            border: 1px solid {T("color.border")}; border-radius: {T("radius.md")}px;
            padding: 4px 6px; font-weight: 600;
        }}
        QLabel#shortcutEmpty {{ color: {T("color.text.secondary")}; }}
        QLabel#shortcutWarning {{ color: {T("color.warning")}; }}
        QPushButton#shortcutCapture:focus {{
            border: 1px solid {T("color.focus")}; background: {T("color.primary.subtle")};
        }}
        QFrame#shortcutFooter {{
            background: {T("color.bg.base")}; border-top: 1px solid {T("color.border.subtle")};
        }}
    """


def _provider_style() -> str:
    """提供商样式仅作用于专用控件，不影响原有插件和对话框。"""
    return f"""
        QWidget#providerGroup {{ background: transparent; }}
        QFrame#providerEditor {{
            background: {T("color.bg.subtle")}; border: 1px solid {T("color.border.subtle")};
            border-radius: {CARD_RADIUS}px;
        }}
        QFrame#providerFooter {{
            background: {T("color.bg.base")}; border-top: 1px solid {T("color.border.subtle")};
        }}
        QFrame#providerDivider {{ background: {T("color.border")}; }}
        QFrame#providerModel, QLabel#providerTag {{
            background: {T("color.bg.elevated")}; border: 1px solid {T("color.border")};
            border-radius: {T("radius.md")}px;
        }}
        QLabel#providerTag, QLabel#providerState {{
            color: {T("color.text.secondary")}; font-size: {T("font.sm")}px;
        }}
        QLabel#providerTag {{ border-radius: {T("radius.sm")}px; padding: 1px 5px; }}
        QFrame#providerReady {{ border-radius: 4px; background: {T("color.success")}; }}
        QFrame#providerIncomplete {{ border-radius: 4px; background: {T("color.warning")}; }}
        QLabel#providerFeedback[problem="true"] {{ color: {T("color.danger")}; }}
        QPushButton#providerFlat, QPushButton#providerDanger {{
            padding: 3px 6px; border: 1px solid transparent; background: transparent;
        }}
        QPushButton#providerDanger {{ color: {T("color.danger")}; }}
        QPushButton#providerAdd {{
            min-height: 42px; max-height: 50px;
            background: transparent; border: 1px dashed {T("color.border")}; border-radius: {CARD_RADIUS}px;
        }}
        QPushButton#providerAdd:hover, QPushButton#providerFlat:hover, QPushButton#providerDanger:hover {{
            background: {T("color.bg.muted")};
        }}
        QPushButton#providerAdd:focus, QPushButton#providerFlat:focus, QPushButton#providerDanger:focus {{
            border-color: {T("color.focus")};
        }}
    """
