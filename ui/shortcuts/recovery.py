"""无键盘设备的全屏恢复入口，不改变工作区和插件的布局尺寸。"""

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Slot
from PySide6.QtGui import QAction, QEnterEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QWidget

from core.i18n import tr


_EDGE_WIDTH = 144
_EDGE_HEIGHT = 10
_HOVER_MS = 550


class RecoveryEdge(QWidget):
    """仅全屏时在顶边中央接收轻触或鼠标停留，弹出当前窗口的恢复操作。"""

    def __init__(self, window: QMainWindow, fullscreen: QAction, panel: QAction) -> None:
        super().__init__(window)
        self._window = window
        self._fullscreen = fullscreen
        self._panel = panel
        self.setFixedSize(_EDGE_WIDTH, _EDGE_HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide()
        self.menu = QMenu(self)
        self.restore_panel = self.menu.addAction("")
        self.leave_fullscreen = self.menu.addAction("")
        self.restore_panel.triggered.connect(self._show_panel)
        self.leave_fullscreen.triggered.connect(self._leave)
        self._hover = QTimer(self)
        self._hover.setSingleShot(True)
        self._hover.setInterval(_HOVER_MS)
        self._hover.timeout.connect(self._open)
        window.installEventFilter(self)

    @Slot(bool)
    def sync(self, fullscreen: bool) -> None:
        """依据真实窗口状态显示或撤下恢复区，不依赖键位是否可用。"""
        self.setVisible(fullscreen)
        if fullscreen:
            self._center()
            self.raise_()
        else:
            self._hover.stop()
            self.menu.hide()

    def _center(self) -> None:
        self.move((self._window.width() - self.width()) // 2, 0)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """随屏幕变化居中。在窗口隐藏时不允许遗留弹出菜单。"""
        if event.type() == QEvent.Type.Resize:
            self._center()
        elif event.type() == QEvent.Type.Hide:
            self._hover.stop()
            self.menu.hide()
        return False

    def enterEvent(self, event: QEnterEvent) -> None:
        """鼠标停留足够久再展开，避免路过顶边时误触发。"""
        self._hover.start()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        """离开顶边取消本次等待。"""
        self._hover.stop()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """点击或由平台合成的触控点击均可立即展开。"""
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self._open()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def event(self, event: QEvent) -> bool:
        """接收原生触摸序列，松手后弹出，防止同一轻触同时选中菜单项。"""
        if event.type() == QEvent.Type.TouchEnd:
            self._open()
            return True
        if event.type() in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchCancel):
            self._hover.stop()
            event.accept()
            return True
        return super().event(event)

    @Slot()
    def _open(self) -> None:
        """不抢占已有对话框或其他菜单。恢复动作直达原窗口开关。"""
        self._hover.stop()
        if not self.isVisible() or not self._window.isFullScreen() or not self._window.isActiveWindow():
            return
        if QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
            return
        self.restore_panel.setVisible(not self._panel.isChecked())
        self.restore_panel.setText(tr("main_window", "menu.edit.show_skills_panel"))
        self.leave_fullscreen.setText(tr("shortcuts", "leave_fullscreen"))
        inset = (self.width() - self.menu.sizeHint().width()) // 2
        self.menu.popup(self.mapToGlobal(QPoint(inset, self.height())))

    @Slot()
    def _leave(self) -> None:
        if self._fullscreen.isChecked():
            self._fullscreen.trigger()

    @Slot()
    def _show_panel(self) -> None:
        if not self._panel.isChecked():
            self._panel.trigger()
