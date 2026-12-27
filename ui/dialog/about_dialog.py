"""
关于对话框
显示软件 Logo、名称、版本号、版权信息、许可入口与内置字体署名
"""
import os

from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QFont

from InstructionX_UIKit import T, set_property

from core.version import get_instructionx_version_display
from core.i18n import tr

# i18n 文案分组名
_TR_GROUP = "dialog_about"


def _get_logo_path():
    """获取 logo 图片路径（ui/logo.png，不存在时返回空字符串）"""
    ui_dir = os.path.dirname(os.path.dirname(__file__))
    path = os.path.join(ui_dir, "logo.png")
    return path if os.path.exists(path) else ""


def _token_label(text: str, size_key: str, bold: bool = False) -> QLabel:
    """创建居中标签：字号取 UIKit 字阶令牌，语义色走全局 QSS role 属性"""
    label = QLabel(text)
    font = QFont()
    font.setPixelSize(T(size_key))
    font.setBold(bold)
    label.setFont(font)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    if not bold:
        set_property(label, "role", "secondary")
    return label


class AboutDialog(QDialog):
    """关于对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr(_TR_GROUP, "window.title"))
        # 使用最小尺寸而非固定尺寸，保证高 DPI/大字体下内容不被裁切
        self.setMinimumSize(400, 350)
        self.resize(400, 350)
        self.setModal(True)
        self.setWindowFlags(
            Qt.WindowType.Dialog
        )

        self._init_ui()

    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(30, 40, 30, 40)

        layout.addLayout(self._logo_layout())
        layout.addWidget(_token_label("InstructionX - CE", "font.title.lg", bold=True))
        layout.addWidget(_token_label(get_instructionx_version_display(), "font.sm"))
        layout.addWidget(_token_label(tr(_TR_GROUP, "copyright"), "font.xs"))
        layout.addWidget(_token_label(tr(_TR_GROUP, "misans"), "font.xs"))

        statement = _token_label(tr(_TR_GROUP, "statement"), "font.xs")
        statement.setWordWrap(True)
        layout.addWidget(statement)
        layout.addStretch()

    def _logo_layout(self) -> QHBoxLayout:
        """保持标识居中，并为没有图标文件的部署保留占位提示。"""
        logo_label = QLabel()
        logo_label.setFixedSize(128, 128)
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_label.setScaledContents(False)
        logo_path = _get_logo_path()
        pixmap = QPixmap(logo_path) if logo_path else QPixmap()

        if not pixmap.isNull():
            scaled = pixmap.scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            logo_label.setPixmap(scaled)
        else:
            logo_label.setText(tr(_TR_GROUP, "logo.placeholder"))
            set_property(logo_label, "role", "tertiary")

        # 用水平布局让 Logo 居中
        logo_container = QHBoxLayout()
        logo_container.addStretch()
        logo_container.addWidget(logo_label)
        logo_container.addStretch()
        return logo_container
