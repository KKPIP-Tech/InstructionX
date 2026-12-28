"""明确进入、显式完成的录制器。只处理焦点控件收到的按键，不采集文本。"""

from PySide6.QtCore import QEvent, Qt, Signal, Slot
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QWidget

from core.commands.bindings import MAX_STEPS, Sequence
from core.i18n import tr
from ui.shortcuts.codec import MODIFIERS, native, normalize, parse, portable
from ..common import BUTTON_HEIGHT, PAGE_SPACING, action_button
from .entries import combinations


class Capture(QPushButton):
    """按下修饰键或长按不推进步骤。Esc 只取消录制，回车提交已有步骤。"""

    step = Signal(object)
    invalid = Signal()
    cancelled = Signal()
    finished = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("shortcutCapture")
        self.setMinimumHeight(BUTTON_HEIGHT)
        self.setAutoDefault(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def event(self, event: QEvent) -> bool:
        """只在录制控件内拦截 Qt 快捷键预处理，Tab 仍能移到完成与取消按钮。"""
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """每次只接收有效主键，拒绝 AltGr、死键和不可往返的组合值。"""
        event.accept()
        if event.isAutoRepeat() or event.key() in MODIFIERS:
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            return
        if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.finished.emit()
            return
        if event.modifiers() & Qt.KeyboardModifier.GroupSwitchModifier:
            self.invalid.emit()
            return
        try:
            key = normalize(QKeySequence(event.keyCombination()))
            if parse(portable(key)) != key:
                raise ValueError("该按键不能用作快捷键")
        except (ValueError, TypeError, OverflowError):
            self.invalid.emit()
            return
        self.step.emit(key)


class Recorder(QWidget):
    """一次只录一条完整序列。点击完成接受一段或两段，额外输入不会静默截断。"""

    accepted = Signal(object)
    cancelled = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.steps: Sequence = ()
        self._invalid = False
        self.capture = Capture(self)
        self.finish = action_button(self, "primary")
        self.cancel = action_button(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(PAGE_SPACING)
        row.addWidget(self.capture, 1)
        row.addWidget(self.finish)
        row.addWidget(self.cancel)
        self.finish.clicked.connect(self._finish)
        self.cancel.clicked.connect(self.cancelled)
        self.capture.cancelled.connect(self.cancelled)
        self.capture.finished.connect(self._finish)
        self.capture.step.connect(self._step)
        self.capture.invalid.connect(self._reject)
        self.capture.clicked.connect(self.start)
        self.retranslate_ui()

    @Slot()
    def start(self) -> None:
        """重新开始录制，不读取当前控件的文字内容。"""
        self.clear()
        self.capture.setFocus(Qt.FocusReason.OtherFocusReason)

    def clear(self) -> None:
        """清除本轮组合，不保留按键历史。"""
        self.steps = ()
        self._invalid = False
        self.retranslate_ui()

    @Slot()
    def _reject(self) -> None:
        self._invalid = True
        self.steps = ()
        self.retranslate_ui()

    @Slot(object)
    def _step(self, step: Sequence) -> None:
        if len(self.steps) >= MAX_STEPS:
            self._reject()
            return
        self.steps += step
        self._invalid = False
        self.retranslate_ui()

    @Slot()
    def _finish(self) -> None:
        if self.steps:
            self.accepted.emit(self.steps)

    def retranslate_ui(self) -> None:
        """更新录制的当前步骤，切换语言不丢失已经录下的首段。"""
        self.cancel.setText(tr("common", "cancel"))
        self.finish.setText(tr("shortcuts", "finish"))
        self.finish.setEnabled(bool(self.steps))
        message = tr("shortcuts", "record_invalid" if self._invalid else "record_first")
        if len(self.steps) == 1:
            message = tr("shortcuts", "record_next", key=native(self.steps))
        elif self.steps:
            message = combinations((self.steps,))
        self.capture.setText(message.replace("&", "&&"))
        self.capture.setAccessibleName(message)
        self.capture.setToolTip(tr("shortcuts", "record_hint"))
