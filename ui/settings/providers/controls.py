"""提供商列表与编辑器共享的轻量控件。"""

from html import escape

from PySide6.QtCore import QEvent, QSize, Qt, Slot
from PySide6.QtGui import QIcon, QResizeEvent
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import T, get_pixmap
from InstructionX_UIKit.theme import ThemeManager
from ..common import BUTTON_HEIGHT, PAGE_SPACING, label

_FIELD_GAP = 5
_ICON = 16
_TEXT_INSET = 2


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


class CompactName(QLabel):
    """按可用宽度截断外部名称，完整名称可通过悬停及辅助技术获取。"""

    def __init__(self, text: str, parent: QWidget):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.set_name(text)

    def set_name(self, value: str) -> None:
        """设置用户输入的原始名称，并同步无障碍文本。"""
        self.setAccessibleName(value)
        self._fit()
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        """保留原文的期望宽度，使用完成主题换肤后的字体度量。"""
        hint = super().sizeHint()
        hint.setWidth(self.fontMetrics().horizontalAdvance(self.accessibleName()) + _TEXT_INSET)
        return hint

    def minimumSizeHint(self) -> QSize:
        """极长名称可以截断，不挤出右边的操作。"""
        return QSize(0, super().minimumSizeHint().height())

    def changeEvent(self, event: QEvent) -> None:
        """主题切换和系统字号变化后按新字体重新计算宽度。"""
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self._fit()
            self.updateGeometry()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """窗口变化时更新省略位置，不改变布局最小宽度。"""
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        raw = self.accessibleName()
        self.setText(self.fontMetrics().elidedText(raw, Qt.TextElideMode.ElideRight, self.width()))
        self.setToolTip(f"<qt>{escape(raw)}</qt>" if self.text() != raw else "")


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
