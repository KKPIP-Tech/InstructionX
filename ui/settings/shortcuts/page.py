"""快捷键页以一个可撤销的草稿覆盖全部命令，切页和关闭共用离开确认。"""

from collections.abc import Callable

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Slot
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from core.commands.bindings import Sequence
from core.commands.editor import EditError, Proposal
from core.commands.policy import Problem
from core.commands.preferences import WAIT_OPTIONS, SettingsError
from core.i18n import get_language_manager, tr
from ui.shortcuts.service import ShortcutService
from utils.logging_tools import LoggerManager, get_name
from ..common import PAGE_MARGIN, PAGE_SPACING, action_button
from ..compact_name import CompactName
from ..prompts import Button, confirm, leave_choice
from .entries import Entries, Filter, combinations, reason
from .listing import CommandList
from .toolbar import Toolbar


class ShortcutPage(QWidget):
    """按命令或实按键检索。每次转移先预览全部受影响范围，一次应用完整草稿。"""

    def __init__(self, parent: QWidget, service: ShortcutService) -> None:
        super().__init__(parent)
        self._service = service
        self.draft = service.configuration.draft()
        self._publishing = False
        self._target: tuple[str, Sequence | None] | None = None
        self.tools = Toolbar(self)
        self.body = CommandList(self)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._layout.addWidget(self.tools)
        self._layout.addWidget(self.body, 1)
        self._footer()
        self.tools.changed.connect(self._filter)
        self.tools.duration.connect(self._set_wait)
        self.tools.lookup.connect(self._lookup)
        self.tools.recorder.accepted.connect(self._accept)
        self.tools.recorder.cancelled.connect(self.cancel_recording)
        self.body.record.connect(self._begin)
        self.body.remove.connect(self._remove)
        self.body.reset.connect(self._reset)
        service.catalog_changed.connect(self._sync)
        service.availability_changed.connect(self._refresh)
        get_language_manager().language_changed.connect(self.retranslate_ui)
        self.retranslate_ui()
        service.desktop.check(service.catalog.policy)

    def _footer(self) -> None:
        self.footer = QFrame(self)
        self.footer.setObjectName("shortcutFooter")
        row = QHBoxLayout(self.footer)
        row.setContentsMargins(PAGE_MARGIN, PAGE_SPACING, PAGE_MARGIN, PAGE_SPACING)
        row.setSpacing(PAGE_SPACING)
        self.restore = action_button(self.footer)
        self.restore.clicked.connect(self._reset_all)
        self.status = CompactName("", self.footer)
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.discard = action_button(self.footer)
        self.discard.clicked.connect(self._discard)
        self.apply = action_button(self.footer, "primary")
        self.apply.clicked.connect(self.save)
        row.addWidget(self.restore)
        row.addWidget(self.status, 1)
        row.addWidget(self.discard)
        row.addWidget(self.apply)
        self._layout.addWidget(self.footer)

    @Slot()
    def retranslate_ui(self) -> None:
        """按当前语言刷新所有标签，保留草稿、搜索条件和等待设置。"""
        self.tools.retranslate_ui(self.draft.wait_ms)
        self.restore.setText(tr("shortcuts", "reset_all"))
        self.discard.setText(tr("shortcuts", "discard"))
        self.apply.setText(tr("shortcuts", "apply"))
        self._refresh(force=True)

    @Slot()
    def _sync(self) -> None:
        if self._publishing:
            return
        catalog = self._service.catalog
        if not self.draft.dirty and self.draft.base is not self._service.configuration.document:
            self._discard()
            return
        self.draft.rebase(catalog.commands, catalog.revision)
        if self._target and self._target[0] and self._target[0] not in catalog.commands:
            self.cancel_recording()
            self._fail(reason(Problem.MISSING))
        self._refresh()

    @Slot()
    def _refresh(self, *, force: bool = False) -> None:
        """更新状态，不修改动作本身。用户输入和原始配置一律不写入日志。"""
        if self._publishing:
            return
        catalog = self._service.catalog
        if self.draft.catalog_revision != catalog.revision:
            self.draft.rebase(catalog.commands, catalog.revision)
        readonly = self.draft.base.issue is not None
        entries = Entries(self._service, self.draft).all()
        self.body.update_entries(entries, readonly, force=force)
        self.tools.wait.setEnabled(not readonly)
        self.restore.setEnabled(not readonly)
        self.apply.setEnabled(self.draft.dirty and not readonly and not self._service.desktop.pending)
        self.discard.setVisible(self.draft.dirty)
        self.status.set_name(tr("shortcuts", "pending") if self.draft.dirty else "")
        self.body.description.setText(self._notice())
        self._filter()

    def _notice(self) -> str:
        if self.draft.base.issue:
            return tr("shortcuts", f"issue.{self.draft.base.issue.value}")
        if self.draft.base.invalid_wait:
            return tr("shortcuts", "bad_wait")
        if any(Filter.CONFLICT in row.entry.filters for row in self.body.cards.values()):
            return tr("shortcuts", "conflicts")
        if self._service.desktop.pending:
            return tr("shortcuts", "checking")
        if self._service.desktop.partial:
            return tr("shortcuts", "partial")
        return tr("shortcuts", "hint")

    @Slot()
    def _filter(self) -> None:
        text = "" if self.tools.key else self.tools.search.text()
        self.body.select(Filter(self.tools.filter.currentData()), text, self.tools.key)

    @Slot(int)
    def _set_wait(self, value: int) -> None:
        self.draft.wait_ms = value
        self._refresh()

    @Slot()
    def _lookup(self) -> None:
        self._begin("", None)

    @Slot(str, object)
    def _begin(self, command_id: str, previous: Sequence | None) -> None:
        """空命令 ID 表示按键反查，其余记录待替换的备选键。"""
        self._target = command_id, previous
        self.body.setEnabled(False)
        self.footer.setEnabled(False)
        message = tr("shortcuts", "lookup")
        if command_id:
            message = tr("shortcuts", "record_for", title=self.body.cards[command_id].entry.title)
        self.tools.begin(message)

    @Slot()
    def cancel_recording(self) -> bool:
        """结束当前录制并返回是否消耗本次 Esc，不退出整个设置窗口。"""
        if self._target is None:
            return False
        self._target = None
        self.tools.end()
        self.body.setEnabled(True)
        self.footer.setEnabled(True)
        self.tools.find.setFocus()
        return True

    @Slot(object)
    def _accept(self, key: Sequence) -> None:
        if self._target is None:
            return
        command_id, previous = self._target
        self.cancel_recording()
        if not command_id:
            self.tools.set_key(key)
            return
        try:
            proposal = self.draft.preview(command_id, key, previous)
            if proposal.transfer and not self._confirm_transfer(proposal):
                return
            self._edit(lambda: self.draft.accept(proposal))
        except EditError as error:
            self._fail(reason(error.reason))

    def _confirm_transfer(self, proposal: Proposal) -> bool:
        """包含被转移者、受影响的全局或插件范围以及变更前后的全部键。"""
        lines = [tr("shortcuts", "transfer_note")]
        for change in proposal.changes:
            entry = self.body.cards[change.id].entry
            lines.append(f"{entry.title} · {entry.source}\n{change.id}\n"
                         f"{combinations(change.before)} → {combinations(change.after)}")
        return confirm(self, tr("shortcuts", "transfer"), "\n\n".join(lines), tr("shortcuts", "transfer"))

    @Slot(str, object)
    def _remove(self, key: str, binding: Sequence | None) -> None:
        self._edit(lambda: self.draft.remove(key, binding))

    @Slot(str)
    def _reset(self, key: str) -> None:
        self._edit(lambda: self.draft.reset(key))

    @Slot()
    def _reset_all(self) -> None:
        if confirm(self, tr("shortcuts", "title"), tr("shortcuts", "reset_note"), self.restore.text()):
            self._edit(self.draft.reset_all)

    def _edit(self, operation: Callable[[], None]) -> None:
        """只改草稿，转移预览期间也可能发生目录变化。"""
        try:
            operation()
        except EditError as error:
            self._fail(reason(error.reason))
            return
        self._update_draft()
        QTimer.singleShot(0, self.body, self.body.scroll_to_editor)

    def _update_draft(self) -> None:
        with QSignalBlocker(self.tools.wait):
            self.tools.wait.setCurrentIndex(WAIT_OPTIONS.index(self.draft.wait_ms))
        self._refresh()

    @Slot()
    def _discard(self) -> None:
        self.draft = self._service.configuration.draft()
        self._update_draft()

    @Slot()
    def save(self) -> bool:
        """尝试发布完整草稿，失败停留本页，返回是否可安全离开。"""
        if self._publishing or self._target is not None:
            return False
        message = ""
        self._publishing = True
        try:
            self._service.apply(self.draft)
        except EditError as error:
            message = reason(error.reason)
        except SettingsError as error:
            message = tr("shortcuts", f"issue.{error.issue.value}")
        finally:
            self._publishing = False
        if message:
            self._sync()
            self._fail(message)
            return False
        self._discard()
        return True

    def _fail(self, message: str) -> None:
        LoggerManager().warning(get_name(), "快捷键设置操作未完成，已保留草稿")
        QMessageBox.warning(self, tr("shortcuts", "title"), message)

    def try_leave(self) -> bool:
        """切换与关闭共享同一确认。未录完的按键不计为已接受的修改。"""
        self.cancel_recording()
        if not self.draft.dirty:
            return True
        choice = leave_choice(self, tr("shortcuts", "title"), tr("shortcuts", "leave"))
        if choice == Button.Save:
            return self.save()
        if choice == Button.Discard:
            self._discard()
            return True
        return False
