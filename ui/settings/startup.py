"""启动页在保存成功后更新示意图，不直接切换正在使用的窗口。"""

from PySide6.QtCore import QSignalBlocker, Qt, Slot
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from core.display_preferences import STARTUP_FULLSCREEN, STARTUP_SKILLS_VISIBLE, StartupPreferences
from core.i18n import tr
from InstructionX_UIKit import T
from InstructionX_UIKit.components import Dialog, Switch
from InstructionX_UIKit.theme import ThemeManager

from .common import PAGE_SPACING, OptionRow, PageBody, label

_PREVIEW_WIDTH = 320
_PREVIEW_HEIGHT = 134
_PREVIEW_PADDING = 7
_BAR_HEIGHT = 20
_GAP = 4


class LayoutPreview(QFrame):
    """按两个启动选项显示标题栏、技能面板与插件区的相对位置。"""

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
        self.workspace.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_bar)
        layout.addWidget(self.panel)
        layout.addWidget(self.workspace, 1)
        ThemeManager.instance().theme_changed.connect(self._refresh_theme)
        self._refresh_theme()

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
    """启动设置即时保存、下次生效。写入失败时恢复原开关和示意图。"""

    def __init__(self, parent: QWidget, preferences: StartupPreferences):
        super().__init__(parent)
        self._preferences = preferences
        state = preferences.load()
        self.fullscreen = Switch(state.fullscreen, parent=self.content)
        self.skills = Switch(state.skills_visible, parent=self.content)
        self._full_row = OptionRow("expand", self.fullscreen, self.content)
        self._skills_row = OptionRow("layout-left", self.skills, self.content)
        self.rows.addWidget(self._full_row)
        self.rows.addWidget(self._skills_row)
        self.rows.addSpacing(PAGE_SPACING)
        self.preview = LayoutPreview(self.content)
        self.rows.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)
        self.caption = label(self.content, secondary=True)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rows.addWidget(self.caption)
        self.rows.addStretch(1)
        self.fullscreen.toggled.connect(self._save_fullscreen)
        self.skills.toggled.connect(self._save_skills)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """更新页面文字，保留当前两个开关的选择。"""
        self.set_header(tr("settings", "startup"), tr("settings", "startup.note"))
        self._full_row.set_text(tr("settings", "startup.fullscreen"), tr("settings", "startup.f11"))
        self._skills_row.set_text(tr("settings", "startup.skills"), tr("settings", "startup.f12"))
        self.preview.panel.setText(tr("settings", "density"))
        self.preview.workspace.setText(tr("settings", "startup.workspace"))
        self._refresh_preview()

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
