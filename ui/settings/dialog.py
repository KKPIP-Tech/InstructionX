"""统一设置窗口，固定分类导航，按需创建并保留各页。"""

from collections.abc import Callable
from enum import Enum, auto

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal, Slot
from PySide6.QtGui import QIcon, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget,
)

from core.display_preferences import StartupPreferences
from core.i18n import get_language_manager, tr
from InstructionX_UIKit import T, get_pixmap
from InstructionX_UIKit.components import ComboBox
from InstructionX_UIKit.theme import ThemeManager
from ui.dialog_geometry import fit_dialog
from ui.rhi_surface import prepare_rhi_surface
from ui.shortcuts.service import ShortcutService
from ui.usage_panel import UsagePanel

from .about import AboutPage
from .appearance import AppearancePage
from .common import ICON_SIZE, PAGE_SPACING, PageBody, action_button
from .providers import ProviderPage
from .shortcuts import ShortcutPage
from .startup import StartupPage
from .style import settings_style

_INITIAL = QSize(1000, 700)
_MINIMUM = QSize(540, 390)
_RAIL_WIDTH = 184
_RAIL_BREAKPOINT = 800
_NAV_HEIGHT = 40
_NAV_GAP = 5


class SettingsPage(Enum):
    """菜单直达目标，与可见的分类顺序和翻译解耦。"""

    APPEARANCE = auto()
    PROVIDERS = auto()
    USAGE = auto()
    STARTUP = auto()
    SHORTCUTS = auto()
    ABOUT = auto()


_ICONS = {
    SettingsPage.APPEARANCE: "layout-left",
    SettingsPage.PROVIDERS: "database",
    SettingsPage.USAGE: "stats-up-square",
    SettingsPage.STARTUP: "switch-on",
    SettingsPage.SHORTCUTS: "key-command",
    SettingsPage.ABOUT: "info-circle",
}


class _UnavailableShortcuts(PageBody):
    """脱离主窗口单独创建设置时，没有可安全绑定的桌面操作。"""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """更新无宿主时的说明，不自行创建第二套动作。"""
        self.set_header(tr("shortcuts", "title"), tr("shortcuts", "no_host"))


class SettingsDialog(QDialog):
    """主窗口持有的单个设置窗口，窄屏使用顶部分类选择器。"""

    theme_selected = Signal(str)
    density_selected = Signal(str)
    fonts_requested = Signal()
    update_requested = Signal()
    components_requested = Signal()

    def __init__(
        self, parent: QWidget, density: str, startup: StartupPreferences,
        *, plugin_choices: Callable[[], dict[str, str]] = dict,
        shortcuts: ShortcutService | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("settings")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        fit_dialog(self, _INITIAL, _MINIMUM)
        self._density = density
        self._startup = startup
        self._plugin_choices = plugin_choices
        self._shortcuts = shortcuts
        self._pages = {}
        self._categories = tuple(_ICONS)
        self._build_layout()
        self._translate()
        self._refresh_theme()
        get_language_manager().language_changed.connect(self._translate)
        ThemeManager.instance().theme_changed.connect(self._refresh_theme)
        # 用量页会在首次切换时添加原生图表，提前匹配顶层 Surface。
        prepare_rhi_surface(self)

    def _build_layout(self) -> None:
        """侧栏和紧凑导航共享分类顺序与同一个页面栈。"""
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.rail = QWidget(self)
        self.rail.setObjectName("settingsRail")
        nav = QVBoxLayout(self.rail)
        nav.setContentsMargins(PAGE_SPACING, ICON_SIZE, PAGE_SPACING, PAGE_SPACING)
        nav.setSpacing(_NAV_GAP)
        self.buttons = QButtonGroup(self)
        self.picker = ComboBox(size="lg", parent=self)
        for index, category in enumerate(self._categories):
            button = action_button(self.rail)
            button.setObjectName("settingsCategory")
            button.setMinimumHeight(_NAV_HEIGHT)
            button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
            button.setCheckable(True)
            self.buttons.addButton(button, index)
            nav.addWidget(button)
            self.picker.addItem("", category)
        nav.addStretch()
        self.buttons.idClicked.connect(self._choose_category)
        self.picker.activated.connect(self._choose_category)
        outer.addWidget(self.rail)
        column = QVBoxLayout()
        column.setSpacing(0)
        self._top = self._top_navigation()
        column.addWidget(self._top)
        self.stack = QStackedWidget(self)
        self.stack.setObjectName("settingsPages")
        column.addWidget(self.stack, 1)
        outer.addLayout(column, 1)
        self._sync_navigation()

    def _top_navigation(self) -> QWidget:
        """紧凑导航仅占一行，始终位于滚动区域之外。"""
        top = QWidget(self)
        layout = QHBoxLayout(top)
        layout.setContentsMargins(PAGE_SPACING, PAGE_SPACING, PAGE_SPACING, 0)
        layout.addWidget(self.picker)
        return top

    @Slot(int)
    def _choose_category(self, index: int) -> None:
        self.select_page(self._categories[index])

    def select_page(self, category: SettingsPage) -> None:
        """按分类懒加载页面，再次进入保留原来的筛选和滚动位置。"""
        current = self.stack.currentWidget()
        if current is not self._pages.get(category) and not self._can_leave(current):
            previous = next(key for key, page in self._pages.items() if page is current)
            self._mark_category(previous)
            return
        if category not in self._pages:
            page = self._create_page(category)
            self.stack.addWidget(page)
            self._pages[category] = page
        self.stack.setCurrentWidget(self._pages[category])
        self._mark_category(category)

    @staticmethod
    def _can_leave(page: QWidget | None) -> bool:
        """需要确认的分类各自管理草稿，用户取消后保留导航和页面。"""
        return not isinstance(page, (ProviderPage, ShortcutPage)) or page.try_leave()

    def _mark_category(self, category: SettingsPage) -> None:
        """同步按钮和窄屏选择器，也处理用户取消切页的情况。"""
        index = self._categories.index(category)
        self.buttons.button(index).setChecked(True)
        if not self.isVisible() or self.focusWidget() in self.buttons.buttons():
            target = self.picker if self.rail.isHidden() else self.buttons.button(index)
            target.setFocus()
        with QSignalBlocker(self.picker):
            self.picker.setCurrentIndex(index)

    def _create_page(self, category: SettingsPage) -> QWidget:
        """按分类创建一次页面并将现有宿主动作连接到对应控件。"""
        if category == SettingsPage.APPEARANCE:
            page = AppearancePage(self.stack, self._density)
            page.theme_selected.connect(self.theme_selected)
            page.density_selected.connect(self.density_selected)
            page.fonts_requested.connect(self.fonts_requested)
            return page
        if category == SettingsPage.PROVIDERS:
            return ProviderPage(self.stack)
        if category == SettingsPage.USAGE:
            return UsagePanel(self.stack, embedded=True)
        if category == SettingsPage.STARTUP:
            return StartupPage(self.stack, self._startup, self._plugin_choices, self._shortcuts)
        if category == SettingsPage.SHORTCUTS:
            if self._shortcuts is None:
                return _UnavailableShortcuts(self.stack)
            return ShortcutPage(self.stack, self._shortcuts)
        if category == SettingsPage.ABOUT:
            page = AboutPage(self.stack)
            page.update_requested.connect(self.update_requested)
            page.components_requested.connect(self.components_requested)
            return page
        raise ValueError(f"未知设置页面: {category!r}")

    @Slot()
    def _translate(self) -> None:
        """更新活动页面与已创建的后台页面，不替换控件。"""
        self.setWindowTitle(tr("settings", "title"))
        self.picker.setAccessibleName(self.windowTitle())
        titles = {
            SettingsPage.APPEARANCE: tr("settings", "appearance"),
            SettingsPage.PROVIDERS: tr("settings", "providers"),
            SettingsPage.USAGE: tr("settings", "usage"),
            SettingsPage.STARTUP: tr("settings", "startup"),
            SettingsPage.SHORTCUTS: tr("shortcuts", "title"),
            SettingsPage.ABOUT: tr("dialog_about", "window.title"),
        }
        for index, category in enumerate(self._categories):
            self.buttons.button(index).setText(titles[category])
            self.picker.setItemText(index, titles[category])
        for page in self._pages.values():
            if isinstance(page, PageBody):
                page.retranslate_ui()
        self._sync_navigation()

    @Slot()
    def _refresh_theme(self) -> None:
        """切换外观后同步窗口和分类图标。"""
        self.setStyleSheet(settings_style())
        for index, name in enumerate(_ICONS.values()):
            icon = QIcon(get_pixmap(name, ICON_SIZE, T("color.text.primary")))
            active = get_pixmap(name, ICON_SIZE, T("color.primary"))
            icon.addPixmap(active, QIcon.Mode.Normal, QIcon.State.On)
            self.buttons.button(index).setIcon(icon)
            self.picker.setItemIcon(index, icon)
        self._sync_navigation()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Esc 优先退出当前行的编辑，再按一次关闭设置窗口。"""
        current = self.stack.currentWidget()
        if event.key() == Qt.Key.Key_Escape:
            if isinstance(current, ShortcutPage) and current.cancel_recording():
                event.accept()
                return
            if isinstance(current, ProviderPage) and current.editor:
                current.try_leave()
                event.accept()
                return
        super().keyPressEvent(event)

    def done(self, result: int) -> None:
        """处理标题栏关闭和代码请求关闭，保留尚未决定是否保存的草稿。"""
        current = self.stack.currentWidget()
        if not self._can_leave(current):
            return
        super().done(result)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """根据窗口宽度切换导航形式。"""
        super().resizeEvent(event)
        self._sync_navigation()

    def _sync_navigation(self) -> None:
        """长翻译可适当加宽侧栏，正文不足时提前切至紧凑导航。"""
        preferred = max(button.sizeHint().width() for button in self.buttons.buttons())
        width = max(_RAIL_WIDTH, preferred + PAGE_SPACING * 2)
        compact = self.width() < _RAIL_BREAKPOINT + width - _RAIL_WIDTH
        self.rail.setFixedWidth(width)
        self.rail.setVisible(not compact)
        self._top.setVisible(compact)
