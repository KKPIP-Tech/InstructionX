"""预览本次查询与草稿的差异。只有用户勾选的变动会写入草稿。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from core.i18n import tr
from core.llm.model_draft import ModelDraft, ModelEntry
from ..common import action_button, label
from .controls import line

_DIALOG_WIDTH = 520
_DIALOG_HEIGHT = 440


class ModelSyncDialog(QDialog):
    """对比远端与本地模型，不自行联网，也不写入磁盘或共享缓存。"""

    def __init__(self, models: ModelDraft, fetched: list[ModelEntry], parent: QWidget):
        super().__init__(parent)
        self.setWindowTitle(tr("dialog_llm_settings", "sync.title"))
        self.resize(_DIALOG_WIDTH, _DIALOG_HEIGHT)
        self._additions, missing = models.differences(fetched)
        layout = QVBoxLayout(self)
        note = label(self, secondary=True)
        note.setText(tr("settings", "models.diff") if self._additions or missing
                     else tr("settings", "models.same"))
        layout.addWidget(note)
        self.items = QListWidget(self)
        self._append(list(self._additions), tr("dialog_llm_settings", "sync.group.new"))
        self._append(missing, tr("settings", "models.missing"))
        layout.addWidget(self.items)
        actions = line()
        cancel = action_button(self)
        cancel.setText(tr("common", "cancel"))
        cancel.clicked.connect(self.reject)
        self.apply_button = action_button(self, "primary")
        self.apply_button.setText(tr("settings", "models.apply"))
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.accept)
        self.items.itemChanged.connect(self._update_button)
        actions.addStretch(1)
        actions.addWidget(cancel)
        actions.addWidget(self.apply_button)
        layout.addLayout(actions)

    def _append(self, keys: list[str], action: str) -> None:
        """区分新增和本地独有条目，后者不一定失效，所有操作均默认不选。"""
        for key in keys:
            item = QListWidgetItem(f"{action}   ·   {key}", self.items)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setCheckState(Qt.CheckState.Unchecked)

    def _checked(self) -> list[str]:
        return [
            item.data(Qt.ItemDataRole.UserRole)
            for item in (self.items.item(index) for index in range(self.items.count()))
            if item.checkState() == Qt.CheckState.Checked
        ]

    def _update_button(self) -> None:
        self.apply_button.setEnabled(bool(self._checked()))

    def apply_to(self, models: ModelDraft) -> None:
        """将所选新增和移除操作应用到指定草稿，原先的已知模型保持原样。"""
        for key in self._checked():
            if key in self._additions:
                models.put(self._additions[key])
            else:
                models.remove(key)
