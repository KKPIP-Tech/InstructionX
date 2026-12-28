"""连续键的非交互提示。作为窗口子控件显示，不改变当前输入焦点。"""

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Slot
from PySide6.QtWidgets import QLabel, QMainWindow

from InstructionX_UIKit import T
from core.i18n import tr
from ui.shortcuts.codec import native


_EDGE = 18
_HORIZONTAL = 14
_VERTICAL = 9
_MISMATCH_MS = 1300


class ChordHint(QLabel):
    """入等待时列出有效续键，未命中其他受管键时短暂说明已取消。"""

    def __init__(self, window: QMainWindow) -> None:
        super().__init__(window)
        self._host = window
        self.setObjectName("shortcutHint")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()
        self._end = QTimer(self)
        self._end.setSingleShot(True)
        self._end.timeout.connect(self.hide)
        window.installEventFilter(self)

    def waiting(self, first: int, options: dict[int, str]) -> None:
        """显示当前首段和剩余可选键，不显示未匹配的输入内容。"""
        keys = "  /  ".join(native((key,)) for key in options)
        self._display(tr("shortcuts", "waiting", first=native((first,)), options=keys))

    def mismatch(self) -> None:
        """提醒用户本次没有执行任何其他命令。"""
        self._display(tr("shortcuts", "mismatch"))
        self._end.start(_MISMATCH_MS)

    def _display(self, text: str) -> None:
        self._end.stop()
        self.setAccessibleName(text)
        self.setStyleSheet(
            f"QLabel#shortcutHint {{ background: {T('color.bg.elevated')}; color: {T('color.text.primary')};"
            f" border: 1px solid {T('color.primary')}; border-radius: {T('radius.md')}px; }}"
        )
        self._position()
        self.show()
        self.raise_()

    def _position(self) -> None:
        metrics = self.fontMetrics()
        available = max(1, self._host.width() - (_EDGE + _HORIZONTAL) * 2)
        text = metrics.elidedText(self.accessibleName(), Qt.TextElideMode.ElideRight, available)
        self.setText(text)
        self.resize(metrics.horizontalAdvance(text) + _HORIZONTAL * 2, metrics.height() + _VERTICAL * 2)
        self.move((self._host.width() - self.width()) // 2, self._host.height() - self.height() - _EDGE)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """随窗口缩放定位，提示不参与主布局。"""
        if event.type() == QEvent.Type.Resize and self.isVisible():
            self._position()
        return False

    @Slot()
    def dismiss(self) -> None:
        """同时撤销超时和提示，避免旧的隐藏信号影响下一轮。"""
        self._end.stop()
        self.hide()
