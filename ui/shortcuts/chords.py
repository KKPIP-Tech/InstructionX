"""按窗口焦点解释两段按键。只在 KeyPress 执行，普通文字及局部操作不重放。"""

from dataclasses import dataclass
from functools import partial
from time import monotonic
from weakref import ReferenceType, ref

from PySide6.QtCore import QEvent, Qt, QObject, QTimer, Slot
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from core.commands.chords import ChordIndex
from core.commands.keymap import Keymap
from core.commands.registry import CommandRegistry
from ui.shortcuts.catalog import Catalog
from ui.shortcuts.codec import DEAD_KEYS, MODIFIERS
from ui.shortcuts.configuration import ShortcutConfiguration
from ui.shortcuts.focus import WindowFocus
from ui.shortcuts.hint import ChordHint
from ui.shortcuts.mount import Mounted, WorkspaceMount


_MILLISECONDS = 1000
_KEY = Qt.Key
_EVENT = QEvent.Type


@dataclass(frozen=True, slots=True)
class Waiting:
    """一轮等待的身份只与按下首段时的窗口焦点、目录及当前挂载相关。"""

    first: int
    serial: int
    deadline: float
    focus: ReferenceType[QWidget]
    page: Mounted | None
    keymap: Keymap
    revision: int


class ChordDispatcher(QObject):
    """每个有效首段只在焦点过滤器解析一次。候选变化或目标失效立即撤回等待。"""

    def __init__(self, focus: WindowFocus, mount: WorkspaceMount, catalog: Catalog,
                 registry: CommandRegistry, configuration: ShortcutConfiguration) -> None:
        super().__init__(focus)
        self._focus = focus
        self._mount = mount
        self._catalog = catalog
        self._registry = registry
        self._configuration = configuration
        self.hint = ChordHint(focus.window)
        self.pending: Waiting | None = None
        self._index = ChordIndex(focus.actions.routes)
        self._timer: QTimer | None = None
        self._serial = 0
        self._held: int | None = None
        focus.actions.routes_changed.connect(self._changed)
        focus.interrupted.connect(self.cancel)
        focus.handle_key = self.handle

    @Slot()
    def _changed(self) -> None:
        self.cancel()
        self._index = ChordIndex(self._focus.actions.routes)

    @Slot()
    def cancel(self) -> None:
        """取消等待，移除旧计时与提示。离开窗口后不保留任何输入状态。"""
        self.pending = None
        self._held = None
        if self._timer is not None:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None
        if isValid(self.hint):
            self.hint.dismiss()

    def _expire(self, serial: int) -> None:
        if self.pending is not None and self.pending.serial == serial:
            self.cancel()

    def _current(self, wait: Waiting) -> bool:
        """即使 GUI 事件队列繁忙也不延长截止时间，不能跨代次转发。"""
        return (self._focus.active() and self._focus.receiver() is wait.focus()
                and self._mount.current is wait.page and self._catalog.keymap is wait.keymap
                and self._registry.revision == wait.revision and monotonic() < wait.deadline)

    def _start(self, first: int) -> None:
        self.cancel()
        if self._catalog.revision != self._registry.revision:
            return
        self._serial += 1
        timeout = self._configuration.document.wait_ms
        self.pending = Waiting(first, self._serial, monotonic() + timeout / _MILLISECONDS,
                               ref(self._focus.receiver()), self._mount.current,
                               self._catalog.keymap, self._registry.revision)
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(partial(self._expire, self._serial))
        self._timer.start(timeout)
        self.hint.waiting(first, self._index.prefixes[first])

    def _finish(self, wait: Waiting, step: int, escape: bool) -> None:
        """先退出等待，再复核激活动作。处理器可以同步更换页面或打开对话框。"""
        command_id = self._index.prefixes[wait.first].get(step)
        self.cancel()
        if escape or not self._current(wait):
            return
        self._held = step
        if not command_id:
            self.hint.mismatch()
            return
        actions = self._focus.actions
        if (wait.first, step) not in actions.routes.get(command_id, ()):
            return
        action = actions.actions.get(command_id)
        if action is not None and isValid(action) and action.isEnabled():
            action.trigger()

    def _should_claim(self, wait: Waiting | None, step: int, escape: bool) -> bool:
        if wait is None:
            return step in self._index.prefixes
        if escape or step in self._index.prefixes[wait.first] or self._index.managed(step):
            return True
        # 本地 QShortcut 可能直接消费按键，不再发出 KeyPress，故在预处理阶段就取消等待。
        self.cancel()
        return False

    def handle(self, event: QKeyEvent) -> bool:
        """只接收当前焦点的预处理与按键事件。返回 True 表示 Qt 不应再次解释该事件。"""
        step = event.keyCombination().toCombined()
        if event.type() == _EVENT.KeyRelease:
            if not event.isAutoRepeat() and step == self._held:
                self._held = None
            return False
        if self._configuration.applying or self._configuration.closed or not self._focus.active():
            self.cancel()
            return False
        if event.key() in DEAD_KEYS or event.modifiers() & Qt.KeyboardModifier.GroupSwitchModifier:
            self.cancel()
            return False
        if event.key() in MODIFIERS:
            return False
        if self.pending and not self._current(self.pending):
            self.cancel()
        wait = self.pending
        escape = event.key() == _KEY.Key_Escape
        if event.isAutoRepeat():
            return self._repeat(event, step)
        if not self._should_claim(wait, step, escape):
            return False
        event.accept()
        if event.type() == _EVENT.KeyPress:
            if wait is None:
                self._start(step)
            else:
                self._finish(wait, step, escape)
        return True

    def _repeat(self, event: QKeyEvent, step: int) -> bool:
        wait = self.pending
        if step in self._index.prefixes or step == self._held or wait and (
                self._index.managed(step) or step in self._index.prefixes[wait.first]):
            event.accept()
            return True
        return False
