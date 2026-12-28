"""将框架的 light / dark / auto 偏好映射到 UIKit 主题。

auto 使用 UIKit 的 system 模式。系统或插件切换主题后，宿主会补回标题栏、
技能面板和工作区的专用样式，不替换 UIKit 资源和令牌。
"""

import sys

from PySide6.QtCore import QObject, Slot
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import T
from InstructionX_UIKit._theme_refresh import replace_sheet
from InstructionX_UIKit.theme import ThemeManager

if sys.platform == "win32":
    import winreg


THEME_MODES = ("light", "dark")
AUTO_THEME = "auto"
_SYSTEM_MODE = "system"
_CLOSE_HOVER_RED = "#E81123"


class _HostStyle(QObject):
    """应用拥有的唯一主题监听器，处理系统和插件直接触发的换肤。"""

    def __init__(self, app: QApplication, manager: ThemeManager) -> None:
        super().__init__(app)
        self.manager = manager
        manager.theme_changed.connect(self.refresh)

    @Slot()
    def refresh(self) -> None:
        """在新版样式表后附加一次宿主选择器，复用上游的分层刷新策略。"""
        app = self.parent()
        sheet = app.styleSheet()
        appendix = _build_compat_qss()
        if not sheet.endswith(appendix):
            replace_sheet(app, sheet + appendix)


def apply_uikit_theme(app: QApplication, theme: str = AUTO_THEME) -> None:
    """应用主题偏好。接受旧 auto 及 UIKit 的 system，非法值抛出 ValueError。"""
    requested = _SYSTEM_MODE if theme == AUTO_THEME else theme
    if requested not in (*THEME_MODES, _SYSTEM_MODE):
        raise ValueError(f"未知主题模式: {theme!r}")
    manager = ThemeManager.instance()
    binding = getattr(app, "_instructionx_style", None)
    if manager.mode != requested:
        manager.set_mode(requested)
    if binding is None or binding.manager is not manager:
        if binding is not None:
            binding.manager.theme_changed.disconnect(binding.refresh)
            binding.deleteLater()
        manager.apply(app)
        binding = _HostStyle(app, manager)
        app._instructionx_style = binding
    binding.refresh()


def requested_theme_mode() -> str:
    """为设置页和偏好存储返回用户选择的模式，跟随系统时始终表示为 auto。"""
    requested = ThemeManager.instance().mode
    return AUTO_THEME if requested == _SYSTEM_MODE else requested


def current_theme_mode() -> str:
    """给自绘控件返回当前生效的 light 或 dark，系统跟随不泄露到配色逻辑。"""
    return ThemeManager.instance().effective_mode


def detect_system_theme() -> str:
    """保留旧调用方的 Windows 注册表单次检测接口，实时跟随由 Qt 负责。

    Returns:
        "dark" 或 "light"；非 Windows 或读取失败时回退 "light"
    """
    if sys.platform == "win32":
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            return "dark" if value == 0 else "light"
        except OSError:
            return "light"
    return "light"


# ===================================================================
# 排除区兼容附录
def _build_compat_qss() -> str:
    """生成排除区（标题栏 / 技能面板 / 工作区占位）兼容 QSS。"""
    return "\n".join((
        _compat_titlebar_qss(),
        _compat_skills_panel_qss(),
        _compat_misc_qss(),
    ))


def _compat_titlebar_qss() -> str:
    """CustomTitleBar 选择器（结构沿用旧 titlebar.qss，颜色取 UIKit 令牌）。"""
    return f"""
/* ==================== 兼容：CustomTitleBar ==================== */
CustomTitleBar {{
    background-color: transparent;
}}
QLabel#titleLogo {{
    background-color: transparent;
    border-radius: 3px;
}}
QLabel#titleText {{
    color: {T("color.text.primary")};
    background: transparent;
    font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
    font-size: 13px;
    font-weight: 600;
    padding-right: 10px;
}}
QMenuBar#titleMenuBar {{
    background: transparent;
    color: {T("color.text.primary")};
    border: none;
    padding: 0px;
    font-size: 14px;
}}
QMenuBar#titleMenuBar::item {{
    background: transparent;
    padding: 8px 14px;
    border-radius: 4px;
}}
QMenuBar#titleMenuBar::item:selected {{
    background-color: {T("color.bg.muted")};
}}
QPushButton#btnMinimize,
QPushButton#btnMaximize,
QPushButton#btnClose {{
    background-color: transparent;
    color: {T("color.text.primary")};
    border: none;
    border-radius: 0px;
    font-size: 12px;
    font-family: "Segoe UI Symbol", "Segoe UI", sans-serif;
    padding: 0px;
    margin: 0px;
    min-width: 40px; max-width: 40px; width: 40px;
    min-height: 40px; max-height: 40px; height: 40px;
}}
QPushButton#btnMinimize:hover,
QPushButton#btnMaximize:hover {{
    background-color: {T("color.bg.muted")};
}}
QPushButton#btnClose:hover {{
    background-color: {_CLOSE_HOVER_RED};
    color: white;
}}
QWidget#windowControls {{
    background: transparent;
}}
"""


def _compat_skills_panel_qss() -> str:
    """SkillsPanel / SkillButton 选择器（结构沿用旧 custom.qss，颜色取令牌）。"""
    panel_bg = T("color.bg.subtle")
    accent = T("color.primary")
    selected = T("color.primary.subtle")
    active_text = T("color.primary")
    active_gradient = (
        f"qlineargradient(x1:0, y1:0, x2:1, y2:0,"
        f" stop:0 {accent}, stop:0.04 {accent},"
        f" stop:0.04 {selected}, stop:1 {selected})"
    )
    expanded_gradient = (
        f"qlineargradient(x1:1, y1:0, x2:0, y2:0,"
        f" stop:0 {accent}, stop:0.04 {accent},"
        f" stop:0.04 {selected}, stop:1 {selected})"
    )
    return f"""
/* ==================== 兼容：SkillsPanel ==================== */
SkillsPanel {{
    background-color: {panel_bg};
    border-bottom: 1px solid {T("color.border")};
}}
SkillsPanel[compact="true"] {{
    border: none;
    background-color: {panel_bg};
}}
SkillsPanel[compact="true"] QWidget#skillsPanelHeader,
SkillsPanel[compact="true"] QStackedWidget,
SkillsPanel[compact="true"] QScrollArea,
SkillsPanel[compact="true"] QWidget#skillsContainer {{
    border: none;
    background-color: {panel_bg};
}}
SkillsPanel QWidget#skillsPanelHeader {{
    background-color: {panel_bg};
}}
SkillsPanel QWidget#skillsPillContainer {{
    background-color: {T("color.bg.muted")};
    border-radius: 12px;
}}
SkillsPanel QPushButton#skillsPillButton {{
    background-color: transparent;
    color: {T("color.text.secondary")};
    border: none;
    border-radius: 9px;
    padding: 2px 12px;
    min-height: 18px;
    max-height: 18px;
    font-size: 12px;
    font-weight: 500;
}}
SkillsPanel QPushButton#skillsPillButton:hover {{
    background-color: {T("color.bg.muted")};
}}
SkillsPanel QPushButton#skillsPillButton[active="true"] {{
    background-color: {accent};
    color: {T("color.on.primary")};
}}
SkillsPanel QPushButton#skillsPillButton[active="true"]:hover {{
    background-color: {T("color.primary.hover")};
}}
SkillsPanel QLabel#skillsSeparator {{
    color: {T("color.border")};
    font-size: 12px;
    background: transparent;
}}
SkillsPanel QLabel#skillsCountLabel {{
    color: {T("color.text.secondary")};
    font-size: 11px;
    background: transparent;
}}
SkillsPanel QScrollArea {{
    border: none;
    background: {panel_bg};
}}
SkillsPanel QScrollBar:horizontal {{
    height: 8px;
    background: transparent;
    margin: 0px;
}}
SkillsPanel QScrollBar::handle:horizontal {{
    background: {T("color.border.strong")};
    border-radius: 4px;
    min-width: 30px;
}}
SkillsPanel QScrollBar::handle:horizontal:hover {{
    background: {T("color.text.tertiary")};
}}
SkillsPanel QScrollBar::add-line:horizontal,
SkillsPanel QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: none;
}}
SkillsPanel QScrollBar::add-page:horizontal,
SkillsPanel QScrollBar::sub-page:horizontal {{
    background: none;
}}
SkillsPanel QWidget#skillsContainer {{
    background-color: {panel_bg};
}}

/* ==================== 兼容：SkillButton ==================== */
SkillButton {{
    border: none;
    border-radius: 8px;
    padding: 2px;
    background-color: transparent;
    color: {T("color.text.primary")};
    text-align: top;
    font-size: 10px;
}}
SkillButton:hover {{
    background-color: {T("color.primary.subtle")};
    border: none;
}}
SkillButton:pressed {{
    background-color: {T("color.border")};
    border: none;
}}
SkillButton[active="true"] {{
    background: {active_gradient};
    border: none;
    border-radius: 8px;
    color: {active_text};
    text-align: top;
    font-weight: 500;
    font-size: 10px;
    padding: 2px;
}}
SkillButton[active="true"]:hover {{
    background: {active_gradient};
    border: none;
    padding: 2px;
}}
SkillButton#skillGroupButton[expanded="true"] {{
    background: {expanded_gradient};
    border: none;
    border-radius: 8px;
    color: {active_text};
    text-align: top;
    font-weight: 500;
    font-size: 10px;
    padding: 2px;
}}
SkillButton#skillGroupButton[expanded="true"]:hover {{
    background: {expanded_gradient};
    border: none;
    padding: 2px;
}}
SkillButton[compact="true"],
SkillButton[compact="true"][active="true"],
SkillButton#skillGroupButton[compact="true"][expanded="true"] {{
    border-radius: 6px;
    padding: 1px;
}}
SkillButton[compact="true"][active="true"] {{
    background: {accent};
    color: {T("color.on.primary")};
}}
SkillButton[compact="true"][active="true"]:hover {{
    background: {T("color.primary.hover")};
}}
SkillsPanel QToolButton#skillsScrollButton {{
    border: none;
    border-radius: 6px;
    padding: 1px;
    background-color: transparent;
}}
SkillsPanel QToolButton#skillsScrollButton:hover {{
    background-color: {selected};
}}
SkillsPanel QToolButton#skillsScrollButton:pressed {{
    background-color: {T("color.border")};
}}
SkillsPanel QToolButton#skillsScrollButton:disabled {{
    background-color: transparent;
}}
"""


def _compat_misc_qss() -> str:
    """WorkArea 占位标签与主窗口错误标签选择器（沿用旧 label.qss 片段）。"""
    return f"""
/* ==================== 兼容：占位 / 错误标签 ==================== */
QLabel[placeholder="true"] {{
    color: {T("color.text.tertiary")};
    font-size: 12px;
}}
QLabel[error="true"] {{
    color: {T("color.danger")};
}}
"""
