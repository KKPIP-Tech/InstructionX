"""按稳定 ID 复用命令行，保留滚动位置和当前的展开状态。"""

from PySide6.QtCore import QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import QVBoxLayout, QWidget

from core.commands.bindings import Sequence
from core.i18n import tr
from ..common import PAGE_MARGIN, PAGE_SPACING, PageBody, label
from .entries import Entry, Filter
from .row import CommandRow


class CommandList(PageBody):
    """只有变化的行需要重建。筛选、切页和国际化均不重建命令或插件。"""

    record = Signal(str, object)
    remove = Signal(str, object)
    reset = Signal(str)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.rows.removeWidget(self.heading)
        self.heading.hide()
        self.rows.setContentsMargins(PAGE_MARGIN, 0, PAGE_MARGIN, PAGE_SPACING)
        self.cards: dict[str, CommandRow] = {}
        self.expanded = ""
        self._readonly = False
        self._rows = QVBoxLayout()
        self._rows.setSpacing(PAGE_SPACING)
        self.rows.addLayout(self._rows)
        self.empty = label(self.content, secondary=True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rows.addWidget(self.empty)
        self.rows.addStretch(1)

    def update_entries(self, entries: list[Entry], readonly: bool, *, force: bool = False) -> None:
        """按目录顺序插入变动行，未变化的行保留键盘焦点和 Qt 对象。"""
        before, self.cards = self.cards, {}
        rebuild = force or readonly != self._readonly
        self._readonly = readonly
        for index, entry in enumerate(entries):
            row = before.get(entry.id)
            if rebuild or row is None or row.entry != entry:
                row = self._make(entry)
            else:
                before.pop(entry.id)
            if self._rows.indexOf(row) != index:
                self._rows.insertWidget(index, row)
            self.cards[entry.id] = row
        for row in before.values():
            self._rows.removeWidget(row)
            row.hide()
            row.deleteLater()
        if self.expanded not in self.cards:
            self.expanded = ""
        self.empty.setText(tr("shortcuts", "no_results"))

    def _make(self, entry: Entry) -> CommandRow:
        row = CommandRow(self.content, entry, self._readonly)
        row.edit_requested.connect(self._toggle)
        row.record_requested.connect(self.record)
        row.remove_requested.connect(self.remove)
        row.reset_requested.connect(self.reset)
        if self.expanded == entry.id:
            row.expand(True)
        return row

    @Slot(str)
    def _toggle(self, command_id: str) -> None:
        if self.expanded in self.cards:
            self.cards[self.expanded].expand(False)
        self.expanded = "" if self.expanded == command_id else command_id
        if self.expanded:
            self.cards[self.expanded].expand(True)
            QTimer.singleShot(0, self, self.scroll_to_editor)

    @Slot()
    def scroll_to_editor(self) -> None:
        """等布局完成后确保编辑区可见，取消折叠或删除后不访问旧对象。"""
        row = self.cards.get(self.expanded)
        if row and row.details and row.isVisible():
            self.ensureWidgetVisible(row.details, 0, PAGE_SPACING)

    def select(self, group: Filter, term: str, key: Sequence | None) -> None:
        """显示符合条件的命令或空状态提示。"""
        found = False
        for row in self.cards.values():
            visible = row.entry.matches(group, term, key)
            found |= visible
            row.setVisible(visible)
        self.empty.setVisible(not found)
