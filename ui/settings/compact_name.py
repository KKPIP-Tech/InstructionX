"""设置页共用的单行外部名称，长文本在窄屏省略。"""

from html import escape

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

_TEXT_INSET = 2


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
