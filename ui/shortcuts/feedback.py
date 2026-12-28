"""命令回执在 Wayland 上使用主窗口内部的提示，避免独立工具窗口抢走输入。"""

from enum import StrEnum

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLabel, QMainWindow, QWidget
from shiboken6 import isValid

from InstructionX_UIKit.components import Alert, Notification


_WAYLAND = "wayland"
_MAX_WIDTH = 360
_TEXT_GUTTER = 64
_MAX_LINES = 5
_MARGIN = 16
_DURATION_MS = 4000


class _Kind(StrEnum):
    """两种 UIKit 组件共用的提示样式。"""

    INFO = "info"
    SUCCESS = "success"
    ERROR = "error"


class _InlineNotice(Alert):
    """随窗口缩放的临时子控件。保持键盘焦点，不拦截点击和顶部恢复入口。"""

    def __init__(self, window: QMainWindow, kind: _Kind, title: str, message: str) -> None:
        super().__init__(type=kind.value, parent=window)
        self.setObjectName("shortcutNotice")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(f"{title} {message}")
        # 标题和正文都可能来自插件，即使包含尖括号也只作为纯文本展示。
        for label in self.findChildren(QLabel):
            label.setTextFormat(Qt.TextFormat.PlainText)
        self._caption = title
        self._message = " ".join(message.split())
        window.installEventFilter(self)
        self._place(window)
        self.show()
        self.raise_()
        QTimer.singleShot(_DURATION_MS, self, self.close)

    def _place(self, window: QMainWindow) -> None:
        """按实际宽度折行，收窄时不让过长的命令名撑开提示。"""
        width = max(1, min(_MAX_WIDTH, window.width() - _MARGIN * 2))
        available = max(1, width - _TEXT_GUTTER)
        metrics = self.fontMetrics()
        self.setFixedWidth(width)
        self.set_title(metrics.elidedText(self._caption, Qt.ElideRight, available))
        self.set_description(metrics.elidedText(self._message, Qt.ElideRight, available * _MAX_LINES))
        self.adjustSize()
        menu = window.menuBar()
        offset = menu.mapTo(window, menu.rect().bottomLeft()).y() if menu.isVisible() else 0
        self.move(max(0, window.width() - width - _MARGIN), offset + _MARGIN)

    def event(self, event: QEvent) -> bool:
        """Alert 自动折行会使子布局延后更新。及时收回多余高度，避免遮挡工作区。"""
        handled = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest and self.isVisible():
            self.adjustSize()
        return handled

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """只跟随父窗口大小变化，不接收或改写任何输入。"""
        if event.type() == QEvent.Type.Resize and isinstance(watched, QMainWindow) and watched is self.parentWidget():
            self._place(watched)
        return False


class CommandFeedback:
    """一个窗口只保留当前操作的最后一条提示，换页时可以同步清掉。"""

    def __init__(self, window: QMainWindow) -> None:
        self._window = window
        self._notice: QWidget | None = None

    def clear(self) -> None:
        """关闭本窗口发出的上一条提示，不影响插件和其他模块的通知。"""
        old, self._notice = self._notice, None
        if old is not None and isValid(old):
            old.close()

    def _show(self, kind: _Kind, title: str, message: str) -> None:
        self.clear()
        # Wayland 合成器可忽略 WA_ShowWithoutActivating，下一次保存或续键会落到通知窗口。
        if QGuiApplication.platformName().startswith(_WAYLAND):
            self._notice = _InlineNotice(self._window, kind, title, message)
        else:
            self._notice = Notification.notify(self._window, title, message, kind.value)

    def success(self, title: str, message: str) -> None:
        """呈现已确认成功的命令标题和脱敏后的说明。"""
        self._show(_Kind.SUCCESS, title, message)

    def info(self, title: str, message: str) -> None:
        """提示无更改或快捷键歧义，不报告保存成功。"""
        self._show(_Kind.INFO, title, message)

    def error(self, title: str, message: str) -> None:
        """展示执行失败和用户可采取的操作。"""
        self._show(_Kind.ERROR, title, message)
