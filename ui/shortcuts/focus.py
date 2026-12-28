"""窗口输入边界。焦点与输入法状态在 Qt 快捷键匹配前生效。"""

from collections.abc import Callable
from weakref import ReferenceType, ref

from PySide6.QtCore import QEvent, QObject, Signal, Slot
from PySide6.QtGui import QAction, QKeyEvent, QShortcutEvent
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

from ui.shortcuts.actions import WindowActions
from ui.shortcuts.local_keys import protected


_EVENT = QEvent.Type
_SUSPEND = frozenset((_EVENT.Hide, _EVENT.WindowDeactivate, _EVENT.Close, _EVENT.FocusOut))
_KEYS = frozenset((_EVENT.ShortcutOverride, _EVENT.KeyPress, _EVENT.KeyRelease))
_RECHECK = frozenset((_EVENT.FocusIn, _EVENT.ShortcutOverride))


class WindowFocus(QObject):
    """只在当前窗口与实际焦点上安装过滤器，窗口失活或用户输入优先时撤回窗口键。"""

    interrupted = Signal()
    ambiguity = Signal()

    def __init__(self, parent: QObject, actions: WindowActions) -> None:
        super().__init__(parent)
        self.actions = actions
        self.window = actions.window
        self._focus: ReferenceType[QWidget] | None = None
        self._preedit = False
        self._closed = False
        self._updating = False
        self.ambiguous: frozenset[int] = frozenset()
        self.handle_key: Callable[[QKeyEvent], bool] | None = None
        self.window.installEventFilter(self)
        actions.registered.connect(self._observe)
        QApplication.instance().focusChanged.connect(self._changed)

    @property
    def focus(self) -> QWidget | None:
        """返回当前仍存活的本窗焦点，不延长插件控件寿命。"""
        widget = self._focus() if self._focus else None
        return widget if widget is not None and isValid(widget) else None

    @Slot(QAction)
    def _observe(self, action: QAction) -> None:
        action.installEventFilter(self)

    @Slot(QWidget, QWidget)
    def _changed(self, previous: QWidget | None, current: QWidget | None) -> None:
        if self._closed:
            return
        before = self.focus
        if before is not None and before is not self.window:
            before.removeEventFilter(self)
        self._focus = None
        self._preedit = False
        if current is not None and current.window() is self.window:
            self._focus = ref(current)
            if current is not self.window:
                current.installEventFilter(self)
        self.interrupted.emit()
        self._sync()

    def _sync(self) -> None:
        """Qt 会在安装过程中发出新的动作或输入查询事件，避免递归改表。"""
        if self._updating or self._closed:
            return
        self._updating = True
        try:
            local = None if self._preedit else protected(self.focus, self.window)
            self.actions.reserve(None if local is None else local | self.ambiguous)
        finally:
            self._updating = False

    def receiver(self) -> QWidget:
        """没有子控件获得焦点时由窗口自身接收，防止子控件事件冒泡造成二次解释。"""
        return self.focus or self.window

    def active(self) -> bool:
        """只接受处于活动状态、没有弹出层和模态窗口的宿主按键。"""
        return bool(not self._closed and not self._preedit and self.window.isVisible()
                    and self.window.isActiveWindow() and not self.window.isMinimized()
                    and QApplication.activePopupWidget() is None and QApplication.activeModalWidget() is None)

    def reset(self) -> None:
        """换页、重新分配或重载时允许重新核对曾经发生的歧义。"""
        self.interrupted.emit()
        if self.ambiguous:
            self.ambiguous = frozenset()
            self._sync()

    def _shortcut(self, event: QShortcutEvent) -> bool:
        if not self.active():
            return True
        if not event.isAmbiguous() or event.key().isEmpty():
            return False
        self.ambiguous = self.ambiguous | {event.key()[0].toCombined()}
        self._sync()
        self.ambiguity.emit()
        return True

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """跟踪真实焦点的预编辑。保留原始输入法事件，不接触其中的文字内容。"""
        if self._closed:
            return False
        kind = event.type()
        if isinstance(watched, QAction):
            return self._shortcut(event) if kind == _EVENT.Shortcut else False
        if kind in _SUSPEND:
            self.interrupted.emit()
        if kind == _EVENT.InputMethod and watched is self.focus:
            self._preedit = bool(event.preeditString())
            self.interrupted.emit()
            self._sync()
        elif kind in _RECHECK and watched is self.focus:
            self._sync()
        if kind in _KEYS and watched is self.receiver() and self.handle_key is not None:
            return self.handle_key(event)
        return False

    def close(self) -> None:
        """断开应用级焦点通知，Qt 在对象销毁时自动撤销其余过滤器。"""
        if self._closed:
            return
        self._closed = True
        self.handle_key = None
        self.interrupted.emit()
        self.window.removeEventFilter(self)
        if self.focus is not None:
            self.focus.removeEventFilter(self)
        self._focus = None
        QApplication.instance().focusChanged.disconnect(self._changed)
