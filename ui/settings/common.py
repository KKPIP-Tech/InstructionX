"""设置中心的滚动容器、标题和选项行。"""

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import T, get_pixmap, set_property
from InstructionX_UIKit.theme import ThemeManager

PAGE_MARGIN = 22
PAGE_SPACING = 10
ROW_PADDING = 15
ROW_HEIGHT = 62
ICON_SIZE = 19
BUTTON_HEIGHT = 32
CARD_RADIUS = 12


def action_button(parent: QWidget, variant: str = "") -> QPushButton:
    """创建操作按钮，variant 对应 UIKit 样式。避免回车误触无关操作。"""
    button = QPushButton(parent)
    button.setAutoDefault(False)
    button.setMinimumHeight(BUTTON_HEIGHT)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if variant:
        set_property(button, "variant", variant)
    return button


def label(parent: QWidget, secondary: bool = False) -> QLabel:
    """创建可换行的纯文本标签，secondary 标记次级说明。"""
    result = QLabel(parent)
    result.setWordWrap(True)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    if secondary:
        set_property(result, "role", "secondary")
    return result


class PageBody(QScrollArea):
    """内容可纵向滚动的设置页，子类向 rows 追加选项控件。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content.setObjectName("settingsBody")
        self.setWidget(self.content)
        self.rows = QVBoxLayout(self.content)
        self.rows.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN)
        self.rows.setSpacing(PAGE_SPACING)
        self.rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.heading = label(self.content)
        self.heading.setObjectName("settingsHeading")
        self.description = label(self.content, secondary=True)
        self.rows.addWidget(self.heading)
        self.rows.addWidget(self.description)
        self.rows.addSpacing(PAGE_SPACING)

    def set_header(self, title: str, description: str = "") -> None:
        """更新标题和可选说明，不重建表单。"""
        self.heading.setText(title)
        self.description.setText(description)
        self.description.setVisible(bool(description))


class OptionRow(QFrame):
    """左侧图标和说明、右侧操作的选项行，标题同时作为控件的无障碍名称。"""

    def __init__(self, icon: str, control: QWidget, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("settingsRow")
        self.setMinimumHeight(ROW_HEIGHT)
        self._icon_name = icon
        self._icon = QLabel(self)
        self._icon.setFixedSize(ICON_SIZE, ICON_SIZE)
        self.control = control
        self.title = label(self)
        self.title.setBuddy(control)
        self.title.setObjectName("settingsRowTitle")
        self.note = label(self, secondary=True)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(self.title)
        text.addWidget(self.note)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(ROW_PADDING, PAGE_SPACING, ROW_PADDING, PAGE_SPACING)
        layout.setSpacing(PAGE_SPACING)
        layout.addWidget(self._icon)
        layout.addLayout(text, 1)
        layout.addWidget(control)
        self._refresh_icon()
        ThemeManager.instance().theme_changed.connect(self._refresh_icon)

    def set_text(self, title: str, note: str = "") -> None:
        """设置选项名称和说明文本，空说明不占空间。"""
        self.title.setText(title)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.control.setAccessibleName(title)
        self.control.setAccessibleDescription(note)

    @Slot()
    def _refresh_icon(self) -> None:
        """使用当前前景色重新获取行图标。"""
        self._icon.setPixmap(get_pixmap(self._icon_name, ICON_SIZE, T("color.text.primary")))
