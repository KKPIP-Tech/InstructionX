"""提供商列表与编辑器共享的轻量控件。"""

from PySide6.QtCore import QSize, Qt, Slot
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import T, get_pixmap
from InstructionX_UIKit.theme import ThemeManager
from ..compact_name import CompactName as CompactName
from ..common import BUTTON_HEIGHT, PAGE_SPACING, label

_FIELD_GAP = 5
_ICON = 16


def column(parent: QWidget) -> QVBoxLayout:
    """返回无外边距的垂直布局，使用页面统一间距。"""
    if type(parent) is QWidget:
        parent.setObjectName("providerGroup")
    layout = QVBoxLayout(parent)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(PAGE_SPACING)
    return layout


def line() -> QHBoxLayout:
    """创建水平排列，控件之间可留出键盘焦点边框。"""
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(PAGE_SPACING)
    return layout


def field(parent: QWidget, control: QWidget, *actions: QWidget) -> tuple[QLabel, QVBoxLayout]:
    """将输入控件、上方标签和可选的同行操作组成字段，返回标签和布局。"""
    title = label(parent, secondary=True)
    title.setBuddy(control)
    row = line()
    row.addWidget(control, 1)
    for action in actions:
        row.addWidget(action)
    layout = QVBoxLayout()
    layout.setSpacing(_FIELD_GAP)
    layout.addWidget(title)
    layout.addLayout(row)
    return title, layout


def divider(parent: QWidget) -> QFrame:
    """创建主题分隔线。"""
    separator = QFrame(parent)
    separator.setObjectName("providerDivider")
    separator.setFixedHeight(1)
    return separator


class IconAction(QPushButton):
    """可选文字的图标按钮，支持主题刷新与展开状态。"""

    def __init__(self, name: str, parent: QWidget, *, disclosure: bool = False):
        super().__init__(parent)
        self._icon_name = name
        self.setObjectName("providerFlat")
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(BUTTON_HEIGHT)
        self.setIconSize(QSize(_ICON, _ICON))
        self.setCheckable(disclosure)
        if disclosure:
            self.toggled.connect(self._refresh)
        else:
            self.setFixedWidth(BUTTON_HEIGHT)
        self._refresh()
        ThemeManager.instance().theme_changed.connect(self._refresh)

    def describe(self, text: str) -> None:
        """设置图标按钮的操作提示及无障碍名称。"""
        self.setToolTip(text)
        self.setAccessibleName(text)

    @Slot()
    def _refresh(self) -> None:
        icon = "nav-arrow-down" if self.isChecked() else self._icon_name
        self.setIcon(QIcon(get_pixmap(icon, _ICON, T("color.text.primary"))))
