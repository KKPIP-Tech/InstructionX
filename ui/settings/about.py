"""关于页，仅在用户主动操作后才检查更新或读取许可证。"""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal, Slot
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QTextBrowser, QVBoxLayout, QWidget

from core.i18n import tr
from core.version import get_instructionx_version_string
from InstructionX_UIKit.components import Dialog
from ui.dialog_geometry import fit_dialog
from utils.logging_tools import LoggerManager, get_name

from .common import PAGE_SPACING, OptionRow, PageBody, action_button, label

_ROOT = Path(__file__).resolve().parents[2]
_LICENSE = _ROOT / "LICENSE"
_LOGO_EDGE = 56
_LICENSE_WIDTH = 700
_LICENSE_HEIGHT = 480


class AboutPage(PageBody):
    """展示框架版本、署名和本地许可，更新及组件许可交给主窗口处理。"""

    update_requested = Signal()
    components_requested = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._add_identity()
        self.update_button = action_button(self.content)
        self.license_button = action_button(self.content)
        self.components_button = action_button(self.content)
        self._updates = OptionRow("refresh", self.update_button, self.content)
        self._license = OptionRow("page", self.license_button, self.content)
        self._components = OptionRow("book", self.components_button, self.content)
        for row in (self._updates, self._license, self._components):
            self.rows.addWidget(row)
        self.rows.addSpacing(PAGE_SPACING)
        self._statement = label(self.content, secondary=True)
        self._credits = label(self.content, secondary=True)
        self.rows.addWidget(self._statement)
        self.rows.addWidget(self._credits)
        self.rows.addStretch(1)
        self.update_button.clicked.connect(self.update_requested)
        self.components_button.clicked.connect(self.components_requested)
        self.license_button.clicked.connect(self._show_license)
        self.retranslate_ui()

    def _add_identity(self) -> None:
        """保留原关于对话框的标识，版本只从框架版本模块取得。"""
        identity = QHBoxLayout()
        identity.setSpacing(PAGE_SPACING)
        logo = QPixmap(str(_ROOT / "ui" / "logo.png"))
        if not logo.isNull():
            icon = QLabel(self.content)
            ratio = self.devicePixelRatioF()
            scaled = logo.scaledToHeight(round(_LOGO_EDGE * ratio), Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            icon.setPixmap(scaled)
            identity.addWidget(icon)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        product = label(self.content)
        product.setObjectName("settingsProduct")
        product.setText("InstructionX - CE")
        self.version = label(self.content, secondary=True)
        titles.addWidget(product)
        titles.addWidget(self.version)
        identity.addLayout(titles, 1)
        self.rows.addLayout(identity)
        self.rows.addSpacing(PAGE_SPACING)

    def retranslate_ui(self) -> None:
        """就地更新版本操作和署名文案。"""
        self.set_header(tr("dialog_about", "window.title"))
        self.version.setText(tr("settings", "version", version=get_instructionx_version_string()))
        self._updates.set_text(tr("settings", "updates"), tr("settings", "updates.note"))
        self.update_button.setText(tr("dialog_update", "title"))
        self._license.set_text(tr("settings", "license"))
        self.license_button.setText(tr("settings", "view"))
        self._components.set_text(tr("main_window", "menu.help.licenses"), tr("settings", "third_party"))
        self.components_button.setText(tr("settings", "view"))
        self._statement.setText(tr("dialog_about", "statement"))
        self._credits.setText("\n".join((tr("dialog_about", "copyright"), tr("dialog_about", "misans"))))

    @Slot()
    def _show_license(self) -> None:
        """按需读取项目根目录的许可证原文，文件不完整时保留其他功能。"""
        try:
            text = _LICENSE.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            LoggerManager().error(get_name(), f"读取框架许可证失败: {exc}")
            Dialog.info(self, tr("common", "error"), tr("settings", "license.error"))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("settings", "license"))
        fit_dialog(dialog, QSize(_LICENSE_WIDTH, _LICENSE_HEIGHT))
        layout = QVBoxLayout(dialog)
        content = QTextBrowser(dialog)
        content.setPlainText(text)
        layout.addWidget(content)
        close = action_button(dialog)
        close.setText(tr("common", "close"))
        close.clicked.connect(dialog.accept)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        dialog.exec()
        dialog.deleteLater()
