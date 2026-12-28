"""模型列表行。展开后可直接修改显示名及上下文，其余字段复用完整表单。"""

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import QFrame, QWidget

from core.i18n import tr
from core.llm.model_draft import ModelEntry
from InstructionX_UIKit.components import LineEdit, SpinBox, Switch
from ui.dialog.llm_settings.constants import CONTEXT_LENGTH_MAX
from ..common import PAGE_SPACING, action_button
from .controls import CompactName, IconAction, column, field, line

_CONTEXT_STEP = 1024


class ModelRow(QFrame):
    """呈现单个模型，只有显式的字段编辑才会向草稿发送差量。"""

    changed = Signal(dict)
    edit_requested = Signal(str)
    remove_requested = Signal(str)

    def __init__(self, entry: ModelEntry, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("providerModel")
        self.model_id = entry["id"]
        self._hidden = bool(entry.get("hidden"))
        self._layout = column(self)
        self._layout.setContentsMargins(*([PAGE_SPACING] * 4))
        self._build_header(entry)
        self.details = QWidget(self)
        self._build_details(entry)
        self.details.hide()
        self._layout.addWidget(self.details)
        self.expand.toggled.connect(self.details.setVisible)
        self.retranslate_ui()

    def _build_header(self, entry: ModelEntry) -> None:
        row = line()
        self.expand = IconAction("nav-arrow-right", self, disclosure=True)
        self.expand.setVisible(not self._hidden)
        self._title = CompactName(self.model_id, self)
        self._title.setBuddy(self.expand)
        self.enabled = Switch(checked=bool(entry.get("enabled", True)), parent=self)
        self.enabled.setVisible(not self._hidden)
        self.remove = IconAction("undo" if self._hidden else "trash", self)
        self.enabled.toggled.connect(self._toggle)
        self.remove.clicked.connect(self._request_change)
        row.addWidget(self.expand)
        row.addWidget(self._title, 1)
        row.addWidget(self.enabled)
        row.addWidget(self.remove)
        self._layout.addLayout(row)

    def _build_details(self, entry: ModelEntry) -> None:
        self.name = LineEdit(str(entry.get("name") or self.model_id), size="lg", parent=self.details)
        self._name_label, name = field(self.details, self.name)
        length = entry.get("context_length") or 0
        self.context = SpinBox(
            maximum=CONTEXT_LENGTH_MAX, value=length if isinstance(length, int) else 0,
            step=_CONTEXT_STEP, size="lg", parent=self.details,
        )
        self._context_label, context = field(self.details, self.context)
        self.more = action_button(self.details)
        self.more.clicked.connect(self._edit)
        self.name.textChanged.connect(self._rename)
        self.context.valueChanged.connect(self._resize_context)
        inputs = line()
        inputs.addLayout(name, 1)
        inputs.addLayout(context, 1)
        layout = column(self.details)
        layout.addLayout(inputs)
        layout.addWidget(self.more, 0, Qt.AlignmentFlag.AlignLeft)

    def retranslate_ui(self) -> None:
        """同步字段和各图标操作的无障碍提示。"""
        self.expand.describe(tr("dialog_llm_settings", "model_edit.title_edit") + " · " + self.model_id)
        self.enabled.setAccessibleName(tr("settings", "models.enable", model=self.model_id))
        action = tr("settings", "models.restore") if self._hidden else tr("settings", "models.remove")
        self.remove.describe(action)
        self._name_label.setText(tr("dialog_llm_settings", "model_edit.field.name"))
        self.name.setPlaceholderText(tr("dialog_llm_settings", "model_edit.field.name_placeholder"))
        self._context_label.setText(tr("dialog_llm_settings", "model_edit.field.context_length"))
        self.context.setSpecialValueText(tr("dialog_llm_settings", "model_edit.unset"))
        self.more.setText(tr("settings", "models.more"))

    @Slot()
    def _request_change(self) -> None:
        self.remove_requested.emit(self.model_id)

    @Slot()
    def _edit(self) -> None:
        self.edit_requested.emit(self.model_id)

    @Slot(bool)
    def _toggle(self, enabled: bool) -> None:
        self.changed.emit({"id": self.model_id, "enabled": enabled})

    @Slot(str)
    def _rename(self, name: str) -> None:
        self.changed.emit({"id": self.model_id, "name": name.strip() or self.model_id})

    @Slot(int)
    def _resize_context(self, length: int) -> None:
        self.changed.emit({"id": self.model_id, "context_length": length or None})
