"""启动页在保存成功后更新示意图，不直接切换正在使用的窗口。"""

from collections.abc import Callable
from html import escape

from PySide6.QtCore import QSignalBlocker, Qt, Slot
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from core.commands.builtins import FULL_SCREEN, SKILLS_PANEL
from core.display_preferences import STARTUP_FULLSCREEN, STARTUP_SKILLS_VISIBLE, StartupPreferences
from core.i18n import tr
from InstructionX_UIKit import T
from InstructionX_UIKit.components import ComboBox, Dialog, Switch
from InstructionX_UIKit.theme import ThemeManager
from ui.shortcuts.service import ShortcutService

from .common import PAGE_SPACING, OptionRow, PageBody, label

_PREVIEW_WIDTH = 320
_PREVIEW_HEIGHT = 134
_PREVIEW_PADDING = 7
_BAR_HEIGHT = 20
_GAP = 4
_PLUGIN_WIDTH = 220


class LayoutPreview(QFrame):
    """按启动选项示意标题栏、技能面板与默认打开的插件。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFixedSize(_PREVIEW_WIDTH, _PREVIEW_HEIGHT)
        self.setObjectName("startupPreview")
        layout = QVBoxLayout(self)
        layout.setSpacing(_GAP)
        layout.setContentsMargins(*([_PREVIEW_PADDING] * 4))
        self.title_bar = QLabel("InstructionX - CE", self)
        self.title_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_bar.setFixedHeight(_BAR_HEIGHT)
        self.panel = QLabel(self)
        self.panel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.panel.setFixedHeight(_BAR_HEIGHT)
        self.workspace = QLabel(self)
        self.workspace.setObjectName("startupWorkspace")
        self.workspace.setTextFormat(Qt.TextFormat.PlainText)
        self.workspace.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_bar)
        layout.addWidget(self.panel)
        layout.addWidget(self.workspace, 1)
        ThemeManager.instance().theme_changed.connect(self._refresh_theme)
        self._refresh_theme()

    def set_workspace(self, name: str) -> None:
        """按预览宽度省略过长的插件名，避免插件提供的文本改变布局。"""
        width = _PREVIEW_WIDTH - 2 * (_PREVIEW_PADDING + _GAP)
        text = self.workspace.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, width)
        self.workspace.setText(text)

    @Slot()
    def _refresh_theme(self) -> None:
        """预览颜色取自当前主题，与实际工作区区分。"""
        self.setStyleSheet(f"""
            QFrame#startupPreview {{
                background: {T("color.bg.elevated")}; border: 1px solid {T("color.border")};
                border-radius: {T("radius.md")}px;
            }}
            QFrame#startupPreview > QLabel {{
                background: {T("color.bg.muted")}; border-radius: {T("radius.sm")}px;
                font-size: {T("font.xs")}px; color: {T("color.text.secondary")};
            }}
            QFrame#startupPreview > QLabel#startupWorkspace {{
                background: {T("color.primary.subtle")}; color: {T("color.primary")};
                font-size: {T("font.sm")}px;
            }}
        """)


class StartupPage(PageBody):
    """启动设置即时保存、下次生效。写入失败时恢复原选择和示意图。"""

    def __init__(
        self, parent: QWidget, preferences: StartupPreferences,
        plugin_choices: Callable[[], dict[str, str]] = dict,
        shortcuts: ShortcutService | None = None,
    ):
        super().__init__(parent)
        self._preferences = preferences
        state = preferences.load()
        self._plugin_id = state.plugin_id
        self._plugin_choices = plugin_choices
        self._shortcuts = shortcuts
        if shortcuts is not None:
            shortcuts.catalog_changed.connect(self._display_hints)
        self.fullscreen = Switch(state.fullscreen, parent=self.content)
        self.skills = Switch(state.skills_visible, parent=self.content)
        self.plugin = ComboBox(size="lg", parent=self.content)
        self.plugin.setSizeAdjustPolicy(ComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.plugin.setFixedWidth(_PLUGIN_WIDTH)
        self._full_row = OptionRow("expand", self.fullscreen, self.content)
        self._skills_row = OptionRow("layout-left", self.skills, self.content)
        self._plugin_row = OptionRow("puzzle", self.plugin, self.content)
        self.rows.addWidget(self._full_row)
        self.rows.addWidget(self._skills_row)
        self.rows.addWidget(self._plugin_row)
        self.rows.addSpacing(PAGE_SPACING)
        self.preview = LayoutPreview(self.content)
        self.rows.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)
        self.caption = label(self.content, secondary=True)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rows.addWidget(self.caption)
        self.rows.addStretch(1)
        self.fullscreen.toggled.connect(self._save_fullscreen)
        self.skills.toggled.connect(self._save_skills)
        self.plugin.currentIndexChanged.connect(self._save_plugin)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """更新页面文字和插件名称，按稳定 ID 保留选择。"""
        self.set_header(tr("settings", "startup"), tr("settings", "startup.note"))
        self._display_hints()
        self.preview.panel.setText(tr("settings", "density"))
        self._refresh_plugins()
        self._refresh_preview()

    @Slot()
    def _display_hints(self) -> None:
        """恢复操作始终提供无键盘说明，按平台显示仍可用的固定键。"""
        full = self._shortcuts.primary(FULL_SCREEN) if self._shortcuts else ""
        panel = self._shortcuts.primary(SKILLS_PANEL) if self._shortcuts else ""
        fullscreen = tr("settings", "startup.f11", shortcut=full) if full else tr("shortcuts", "restore_touch")
        skills = tr("settings", "startup.f12", shortcut=panel) if panel else tr("shortcuts", "restore_link")
        self._full_row.set_text(tr("settings", "startup.fullscreen"), fullscreen)
        self._skills_row.set_text(tr("settings", "startup.skills"), skills)

    def _refresh_plugins(self) -> None:
        """只读技能面板的名称快照。暂时缺失的插件保留原值，仍允许用户清空或替换。"""
        choices = self._plugin_choices()
        self._plugin_unavailable = bool(self._plugin_id and self._plugin_id not in choices)
        note = ""
        with QSignalBlocker(self.plugin):
            self.plugin.clear()
            self.plugin.addItem(tr("settings", "startup.plugin.none"), "")
            for plugin_id, name in choices.items():
                self.plugin.addItem(name, plugin_id)
                self.plugin.setItemData(
                    self.plugin.count() - 1, f"<qt>{escape(name)}</qt>", Qt.ItemDataRole.ToolTipRole,
                )
            if self._plugin_unavailable:
                self.plugin.addItem(tr("settings", "startup.plugin.missing"), self._plugin_id)
                self.plugin.model().item(self.plugin.count() - 1).setEnabled(False)
                note = tr("settings", "startup.plugin.missing_note")
            elif not choices:
                note = tr("settings", "startup.plugin.empty")
            self.plugin.setCurrentIndex(self.plugin.findData(self._plugin_id))
            self.plugin.setEnabled(bool(choices or self._plugin_id))
        self._plugin_row.set_text(tr("settings", "startup.plugin"), note)
        self._show_plugin_choice()

    def _show_plugin_choice(self) -> None:
        """在预览中显示已选插件，未选择或不可用时展示空白工作区。"""
        name = self.plugin.currentText() if self._plugin_id and not self._plugin_unavailable else ""
        self.plugin.setToolTip(f"<qt>{escape(name)}</qt>" if name else "")
        self.preview.set_workspace(name or tr("settings", "startup.workspace"))

    @Slot(int)
    def _save_plugin(self, index: int) -> None:
        """只持久化选择，不实例化插件。失败时按上次保存的 ID 还原下拉框。"""
        if index < 0:
            return
        plugin_id = self.plugin.itemData(index)
        if plugin_id == self._plugin_id:
            return
        if self._preferences.save_plugin_id(plugin_id):
            self._plugin_id = plugin_id
            if self._plugin_unavailable:
                self._refresh_plugins()
            else:
                self._show_plugin_choice()
            return
        with QSignalBlocker(self.plugin):
            self.plugin.setCurrentIndex(self.plugin.findData(self._plugin_id))
        Dialog.info(self, tr("common", "error"), tr("settings", "startup.error"))

    @Slot(bool)
    def _save_fullscreen(self, checked: bool) -> None:
        self._save(STARTUP_FULLSCREEN, self.fullscreen, checked)

    @Slot(bool)
    def _save_skills(self, checked: bool) -> None:
        self._save(STARTUP_SKILLS_VISIBLE, self.skills, checked)

    def _save(self, key: str, control: Switch, checked: bool) -> None:
        """回滚时阻止 toggled 再次保存，确保写失败不产生额外操作。"""
        if not self._preferences.save(key, checked):
            with QSignalBlocker(control):
                control.setChecked(not checked)
            Dialog.info(self, tr("common", "error"), tr("settings", "startup.error"))
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        """同步预览及等价文字，不操作真实插件和当前窗口。"""
        full = self.fullscreen.isChecked()
        visible = self.skills.isChecked()
        self.preview.title_bar.setVisible(not full)
        self.preview.panel.setVisible(visible)
        mode = tr("settings", "startup.full") if full else tr("settings", "startup.normal")
        panel = tr("settings", "startup.visible") if visible else tr("settings", "startup.hidden")
        self.caption.setText(tr("settings", "startup.preview", mode=mode, panel=panel))
