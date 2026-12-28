"""快捷键设置中的单条操作与按需展开的备选键编辑区。"""

from html import escape

from PySide6.QtCore import QEvent, Qt, Signal, Slot
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from InstructionX_UIKit import set_property
from core.commands.bindings import Bindings, Sequence
from core.i18n import tr
from ui.shortcuts.codec import native
from ..common import PAGE_SPACING, ROW_PADDING, action_button, label
from ..compact_name import CompactName
from .entries import Entry, Filter, combinations


_GAP = 5
_KEY_WIDTH = 214
_TEXT_GUARD = 2
_ACTION_WIDTH = 84


class _KeyLabel(QLabel):
    """展示完整主键。备选过多时收成计数，悬停和辅助技术仍可读取每个完整序列。"""

    def __init__(self, keys: Bindings, parent: QWidget) -> None:
        super().__init__(parent)
        self._keys = keys
        self.setObjectName("shortcutKeys" if keys else "shortcutEmpty")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.setAccessibleName(combinations(keys))
        self.ensurePolished()
        self._reflow()

    def changeEvent(self, event: QEvent) -> None:
        """主题、字号改变后重新度量文字及边框。"""
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._reflow()

    def _reflow(self) -> None:
        """按键帽内容区而非控件外宽排版，避免居中后两侧被内边距裁掉。"""
        margins = self.contentsMargins()
        inset = max(PAGE_SPACING * 2, margins.left() + margins.right() + _TEXT_GUARD)
        available = max(1, _KEY_WIDTH - inset)
        metrics = self.fontMetrics()
        full = self.accessibleName()
        text = full
        if len(self._keys) > 1 and metrics.horizontalAdvance(full) > available:
            text = f"{native(self._keys[0])}  (+{len(self._keys) - 1})"
        shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, available)
        self.setText(shown)
        self.setFixedWidth(min(_KEY_WIDTH, metrics.horizontalAdvance(shown) + inset))
        self.setToolTip(f"<qt>{escape(full)}</qt>" if shown != full else "")


class CommandRow(QFrame):
    """展示一个命令。展开时才创建编辑按钮，绑定身份始终用命令 ID。"""

    edit_requested = Signal(str)
    record_requested = Signal(str, object)
    remove_requested = Signal(str, object)
    reset_requested = Signal(str)

    def __init__(self, parent: QWidget, entry: Entry, readonly: bool) -> None:
        super().__init__(parent)
        self.setObjectName("settingsRow")
        self.entry = entry
        self._readonly = readonly
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(ROW_PADDING, PAGE_SPACING, ROW_PADDING, PAGE_SPACING)
        self._column.setSpacing(_GAP)
        self.edit = action_button(self)
        self.edit.setMinimumWidth(_ACTION_WIDTH)
        self.edit.clicked.connect(self._edit)
        self._summary()
        self._status()
        self.details: QWidget | None = None

    def _summary(self) -> None:
        entry = self.entry
        title = CompactName(entry.title, self)
        title.setObjectName("settingsRowTitle")
        caption = entry.source
        if Filter.CHANGED in entry.filters and not entry.missing:
            caption += "  ·  " + tr("shortcuts", "default", keys=combinations(entry.defaults))
        source = CompactName(caption, self)
        set_property(source, "role", "secondary")
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(title)
        text.addWidget(source)
        row = QHBoxLayout()
        row.setSpacing(PAGE_SPACING)
        row.addLayout(text, 1)
        row.addWidget(_KeyLabel(entry.requested, self))
        self._action(row)
        self._column.addLayout(row)
        hint = tr("shortcuts", "default", keys=combinations(entry.defaults))
        self.setToolTip(f"<qt>{escape(entry.id)}<br>{escape(hint)}</qt>")
        self.setAccessibleName(f"{entry.title} · {caption} · {combinations(entry.requested)}")

    def _action(self, row: QHBoxLayout) -> None:
        entry = self.entry
        if entry.fixed and not entry.invalid:
            self.edit.hide()
            lock = QLabel(tr("shortcuts", "locked"), self)
            lock.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lock.setMinimumWidth(_ACTION_WIDTH)
            set_property(lock, "role", "secondary")
            row.addWidget(lock)
            return
        if entry.missing or entry.fixed:
            action = tr("shortcuts", "clean")
        else:
            action = tr("shortcuts", "edit" if entry.requested else "assign")
        self.edit.setText(action)
        self.edit.setAccessibleName(f"{action} · {entry.title}")
        self.edit.setEnabled(not self._readonly)
        row.addWidget(self.edit)

    def _status(self) -> None:
        notes = list(self.entry.notes)
        if self.entry.requested != self.entry.effective and not self.entry.missing:
            notes.insert(0, tr("shortcuts", "effective", keys=combinations(self.entry.effective)))
        if not notes:
            return
        message = label(self, secondary=True)
        if Filter.CONFLICT in self.entry.filters:
            message.setObjectName("shortcutWarning")
        message.setText("\n".join(notes))
        self._column.addWidget(message)

    @Slot()
    def _edit(self) -> None:
        if self.entry.fixed or self.entry.missing:
            self.reset_requested.emit(self.entry.id)
        elif not self.entry.requested and Filter.CHANGED not in self.entry.filters:
            self.record_requested.emit(self.entry.id, None)
        else:
            self.edit_requested.emit(self.entry.id)

    def expand(self, expanded: bool) -> None:
        """只为普通命令展开行内操作，固定键不可编辑。"""
        if self.entry.fixed or self.entry.missing or self._readonly:
            return
        if expanded and self.details is None:
            self._build_details()
        if self.details is not None:
            self.details.setVisible(expanded)
        action = "edit" if self.entry.requested else "assign"
        self.edit.setText(tr("shortcuts", "collapse" if expanded else action))
        self.edit.setAccessibleName(f"{self.edit.text()} · {self.entry.title}")

    def _build_details(self) -> None:
        self.details = QWidget(self)
        self.details.setObjectName("shortcutDetails")
        layout = QVBoxLayout(self.details)
        layout.setContentsMargins(0, _GAP, 0, 0)
        layout.setSpacing(_GAP)
        for value in self.entry.requested:
            layout.addLayout(self._binding(value))
        self.add = action_button(self.details)
        self.add.setText(tr("shortcuts", "add"))
        self.add.clicked.connect(self._record)
        self.unbind = action_button(self.details)
        self.unbind.setText(tr("shortcuts", "clear"))
        self.unbind.setEnabled(bool(self.entry.requested))
        self.unbind.clicked.connect(self._remove)
        self.reset = action_button(self.details)
        self.reset.setText(tr("shortcuts", "reset"))
        self.reset.setEnabled(Filter.CHANGED in self.entry.filters)
        self.reset.clicked.connect(self._reset)
        buttons = QHBoxLayout()
        buttons.setSpacing(_GAP)
        buttons.addWidget(self.add)
        buttons.addStretch()
        buttons.addWidget(self.unbind)
        buttons.addWidget(self.reset)
        layout.addLayout(buttons)
        self._column.addWidget(self.details)

    def _binding(self, value: Sequence) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(CompactName(native(value), self.details), 1)
        for action, slot in (("replace", self._record), ("remove", self._remove)):
            button = action_button(self.details)
            button.setText(tr("shortcuts", action))
            button.setProperty("binding", value)
            button.setAccessibleName(f"{button.text()} · {native(value)}")
            button.clicked.connect(slot)
            row.addWidget(button)
        return row

    def _value(self) -> Sequence | None:
        button = self.sender()
        value = button.property("binding") if isinstance(button, QPushButton) else None
        return tuple(value) if value else None

    @Slot()
    def _record(self) -> None:
        self.record_requested.emit(self.entry.id, self._value())

    @Slot()
    def _remove(self) -> None:
        self.remove_requested.emit(self.entry.id, self._value())

    @Slot()
    def _reset(self) -> None:
        self.reset_requested.emit(self.entry.id)
