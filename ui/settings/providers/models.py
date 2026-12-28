"""在一份提供商草稿内查看、增删及编辑模型。长列表只创建当前页的行。"""

from PySide6.QtCore import QSignalBlocker, Qt, Signal, Slot
from PySide6.QtWidgets import QDialog, QHBoxLayout, QWidget

from core.i18n import tr
from core.llm.model_draft import ModelDraft, ModelEntry
from InstructionX_UIKit.components import LineEdit
from ui.dialog.llm_settings import ModelEditDialog
from ..common import action_button, label
from .controls import IconAction, column, line
from .model_row import ModelRow
from .prompts import confirm, show_failure

_PAGE_SIZE = 6


class ModelSection(QWidget):
    """按需显示模型，保留已隐藏的目录条目以便恢复。"""

    changed = Signal()

    def __init__(self, models: ModelDraft, parent: QWidget):
        super().__init__(parent)
        self.models = models
        self._offset = 0
        self._rows: list[ModelRow] = []
        self._entries: dict[str, ModelEntry] = {}
        self._layout = column(self)
        self._build_header()
        self._body = QWidget(self)
        body = column(self._body)
        self.search = LineEdit(clearable=True, size="lg", parent=self._body)
        self.search.textChanged.connect(self._reset_filter)
        body.addWidget(self.search)
        self._empty = label(self._body, secondary=True)
        body.addWidget(self._empty)
        self._list = QWidget(self._body)
        self._list_layout = column(self._list)
        body.addWidget(self._list)
        body.addLayout(self._actions())
        self._layout.addWidget(self._body)
        self.expand.toggled.connect(self._body.setVisible)
        self.expand.setChecked(True)
        self.reload()
        self.retranslate_ui()

    def _build_header(self) -> None:
        header = line()
        self.expand = IconAction("nav-arrow-right", self, disclosure=True)
        self.fetch = action_button(self)
        header.addWidget(self.expand)
        header.addStretch(1)
        header.addWidget(self.fetch)
        self._layout.addLayout(header)

    def _actions(self) -> QHBoxLayout:
        """添加、显示隐藏项和分页操作固定在模型列表之后。"""
        row = line()
        self.add = action_button(self._body)
        self.add.clicked.connect(self._add)
        self.hidden = action_button(self._body)
        self.hidden.setCheckable(True)
        self.hidden.toggled.connect(self._reset_filter)
        self.previous = IconAction("nav-arrow-left", self._body)
        self.next = IconAction("nav-arrow-right", self._body)
        self._page = label(self._body, secondary=True)
        self._page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.previous.clicked.connect(self._previous)
        self.next.clicked.connect(self._next)
        row.addWidget(self.add)
        row.addWidget(self.hidden)
        row.addStretch(1)
        row.addWidget(self.previous)
        row.addWidget(self._page)
        row.addWidget(self.next)
        return row

    def retranslate_ui(self) -> None:
        """翻译标题和翻页操作，不清空当前筛选与输入。"""
        self.fetch.setText(tr("settings", "models.fetch"))
        self.search.setPlaceholderText(tr("dialog_llm_settings", "sync.search_placeholder"))
        self.add.setText("＋ " + tr("dialog_llm_settings", "model_edit.title_create"))
        self.previous.describe(tr("settings", "models.previous"))
        self.next.describe(tr("settings", "models.next"))
        self._update_labels()
        for row in self._rows:
            row.retranslate_ui()

    def _update_labels(self) -> None:
        visible = [entry for entry in self._entries.values() if not entry.get("hidden")]
        hidden = len(self._entries) - len(visible)
        self.hidden.setVisible(bool(hidden))
        self.hidden.setText(tr("settings", "models.hidden", count=hidden))
        self.expand.setText(tr("dialog_llm_settings", "model.section.title")
                            + tr("dialog_llm_settings", "model.section.count", count=len(visible)))
        filtered = self.search.text().strip() or self.hidden.isChecked()
        message = tr("settings", "providers.no_match") if filtered else tr("settings", "models.empty")
        self._empty.setText(message)

    def reload(self, *, select: str = "") -> None:
        """同步草稿中的条目，可定位刚添加或编辑的模型 ID。"""
        self._entries = {entry["id"]: entry for entry in self.models.entries(include_hidden=True)}
        if select or not any(entry.get("hidden") for entry in self._entries.values()):
            with QSignalBlocker(self.hidden):
                self.hidden.setChecked(False)
        if select:
            with QSignalBlocker(self.search):
                self.search.clear()
        self._render(select)

    def _filtered_ids(self) -> list[str]:
        term = self.search.text().casefold().strip()
        hidden = self.hidden.isChecked()
        return [
            key for key, entry in self._entries.items()
            if bool(entry.get("hidden")) == hidden
            and (not term or term in key.casefold() or term in str(entry.get("name")).casefold())
        ]

    def _render(self, select: str = "") -> None:
        """只渲染筛选结果的当前页。重建时保留此前展开的详情。"""
        expanded = {row.model_id for row in self._rows if row.expand.isChecked()}
        for row in self._rows:
            self._list_layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self._rows.clear()
        ids = self._filtered_ids()
        if select in ids:
            self._offset = ids.index(select) // _PAGE_SIZE * _PAGE_SIZE
        self._sync_paging(len(ids))
        for key in ids[self._offset:self._offset + _PAGE_SIZE]:
            row = ModelRow(self._entries[key], self._list)
            row.changed.connect(self._update)
            row.edit_requested.connect(self._edit)
            row.remove_requested.connect(self._remove_or_restore)
            row.expand.setChecked(key in expanded and not self.hidden.isChecked())
            self._list_layout.addWidget(row)
            self._rows.append(row)
        self._empty.setVisible(not ids)
        self._list.setVisible(bool(ids))
        self._update_labels()

    def _sync_paging(self, count: int) -> None:
        last_page = max(0, count - 1) // _PAGE_SIZE
        self._offset = max(0, min(self._offset, last_page * _PAGE_SIZE))
        self.search.setVisible(len(self._entries) > _PAGE_SIZE or bool(self.search.text()))
        self._page.setText(f"{self._offset // _PAGE_SIZE + 1} / {last_page + 1}")
        self.previous.setEnabled(self._offset > 0)
        self.next.setEnabled(self._offset < last_page * _PAGE_SIZE)
        for control in (self.previous, self.next, self._page):
            control.setVisible(count > _PAGE_SIZE)

    @Slot()
    def _reset_filter(self) -> None:
        self._offset = 0
        self._render()

    @Slot()
    def _previous(self) -> None:
        self._offset -= _PAGE_SIZE
        self._render()

    @Slot()
    def _next(self) -> None:
        self._offset += _PAGE_SIZE
        self._render()

    @Slot()
    def _add(self) -> None:
        self._edit("")

    @Slot(str)
    def _edit(self, model_id: str) -> None:
        """复用原有能力互斥、分组和定价表单，结果只应用到当前草稿。"""
        dialog = ModelEditDialog(self._entries.get(model_id), parent=self)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            data = dialog.get_model_data()
        finally:
            dialog.deleteLater()
        if not model_id and data["id"] in self._entries:
            message = tr("settings", "models.replace", model=data["id"])
            if not confirm(self, message, tr("settings", "models.overwrite")):
                return
        if self._update({**data, "hidden": False}):
            self.reload(select=data["id"])

    @Slot(dict)
    def _update(self, data: ModelEntry) -> bool:
        try:
            self.models.put(data)
        except ValueError as error:
            show_failure(self, tr("settings", "models.invalid"), error)
            self.reload()
            return False
        self._entries.setdefault(data["id"], {}).update(data)
        if "enabled" in data or "hidden" in data or "capabilities" in data:
            self.changed.emit()
        return True

    @Slot(str)
    def _remove_or_restore(self, model_id: str) -> None:
        """隐藏目录模型、删除手动添加项，或恢复原先隐藏的模型。"""
        if self._entries[model_id].get("hidden"):
            self._update({"id": model_id, "hidden": False})
        else:
            title = tr("settings", "models.hide") if self.models.is_catalog_model(model_id) else tr("common", "delete")
            message = tr("settings", "models.confirm_remove", action=title, model=model_id)
            if not confirm(self, message, title):
                return
            try:
                self.models.remove(model_id)
                self.changed.emit()
            except ValueError as error:
                show_failure(self, tr("settings", "models.invalid"), error)
        self.reload()
