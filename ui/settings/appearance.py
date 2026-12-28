"""实时更新主窗口的外观设置，持久化由宿主和语言服务负责。"""

from PySide6.QtCore import QSignalBlocker, Signal, Slot
from PySide6.QtWidgets import QWidget

from core.i18n import get_language_manager, tr
from InstructionX_UIKit.components import ComboBox, SegmentedControl
from InstructionX_UIKit.theme import ThemeManager
from ui.skills_panel.panel import SKILLS_PANEL_COMPACT, SKILLS_PANEL_RELAXED
from ui.uikit_theme import AUTO_THEME, THEME_MODES, requested_theme_mode

from .common import OptionRow, PageBody, action_button

_THEMES = (AUTO_THEME, *THEME_MODES)
_DENSITIES = (SKILLS_PANEL_COMPACT, SKILLS_PANEL_RELAXED)
_LANGUAGE_WIDTH = 144


class AppearancePage(PageBody):
    """显示当前主题、技能面板密度、界面语言及字体管理入口。"""

    theme_selected = Signal(str)
    density_selected = Signal(str)
    fonts_requested = Signal()

    def __init__(self, parent: QWidget, density: str):
        super().__init__(parent)
        self._density = density
        self._languages = get_language_manager()
        self.theme = SegmentedControl(size="lg", parent=self.content)
        self.density = SegmentedControl(size="lg", parent=self.content)
        self.language = ComboBox(size="lg", parent=self.content)
        self.language.setMinimumWidth(_LANGUAGE_WIDTH)
        for code in self._languages.available_languages():
            self.language.addItem(self._languages.language_display_name(code), code)
        self.fonts = action_button(self.content)
        self._theme_row = OptionRow("palette", self.theme, self.content)
        self._density_row = OptionRow("layout-left", self.density, self.content)
        self._language_row = OptionRow("translate", self.language, self.content)
        self._fonts_row = OptionRow("text", self.fonts, self.content)
        for row in (self._theme_row, self._density_row, self._language_row, self._fonts_row):
            self.rows.addWidget(row)
        self.retranslate_ui()
        self.theme.currentChanged.connect(self._choose_theme)
        self.density.currentChanged.connect(self._choose_density)
        self.language.currentIndexChanged.connect(self._choose_language)
        self.fonts.clicked.connect(self.fonts_requested)
        ThemeManager.instance().theme_changed.connect(self._sync_theme)

    @Slot()
    def retranslate_ui(self) -> None:
        """切换标签语言并静默恢复用户选择，避免重写偏好。"""
        self.set_header(tr("settings", "appearance"), tr("settings", "appearance.note"))
        self.theme.set_items([
            tr("main_window", "theme.auto"), tr("main_window", "theme.light"),
            tr("main_window", "theme.dark"),
        ], emit=False)
        self._sync_theme()
        self._density_row.set_text(tr("settings", "density"))
        self.density.set_items([
            tr("skills_panel", "mode.compact"), tr("skills_panel", "mode.relaxed"),
        ], emit=False)
        self.density.set_current(_DENSITIES.index(self._density), animate=False, emit=False)
        self._language_row.set_text(tr("settings", "language"))
        with QSignalBlocker(self.language):
            self.language.setCurrentIndex(self.language.findData(self._languages.current_language()))
        self._fonts_row.set_text(tr("settings", "fonts"), tr("settings", "fonts.note"))
        self.fonts.setText(tr("settings", "fonts.manage"))

    @Slot()
    def _sync_theme(self) -> None:
        """系统配色切换时更新说明，同时保留跟随系统的选择。"""
        mode = requested_theme_mode()
        effective = ThemeManager.instance().effective_mode
        current = tr("main_window", f"theme.{effective}")
        note = tr("settings", "theme.current", current=current) if mode == AUTO_THEME else ""
        self._theme_row.set_text(tr("settings", "theme"), note)
        self.theme.set_current(_THEMES.index(mode), animate=False, emit=False)

    @Slot(int)
    def _choose_theme(self, index: int) -> None:
        if index >= 0:
            self.theme_selected.emit(_THEMES[index])

    @Slot(int)
    def _choose_density(self, index: int) -> None:
        if index >= 0:
            self._density = _DENSITIES[index]
            self.density_selected.emit(self._density)

    @Slot(int)
    def _choose_language(self, index: int) -> None:
        code = self.language.itemData(index)
        if code and not self._languages.set_language(code):
            self.retranslate_ui()
