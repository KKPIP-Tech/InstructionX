"""默认模型控件。刷新时保留暂时未出现在目录里的旧选择。"""

from PySide6.QtCore import QSignalBlocker, Slot
from PySide6.QtWidgets import QComboBox, QSizePolicy, QWidget

from core.i18n import tr
from core.llm.provider_draft import ProviderDraft
from InstructionX_UIKit.components import ComboBox, Switch
from ..common import label
from .controls import column, field, line


class ModelDefaults(QWidget):
    """一个聊天或嵌入默认项，嵌入能力由单独开关控制。"""

    def __init__(self, draft: ProviderDraft, parent: QWidget, *, embedding: bool = False):
        super().__init__(parent)
        self._draft = draft
        self._embedding = embedding
        layout = column(self)
        if embedding:
            self._toggle_label = label(self)
            self.toggle = Switch(checked=draft.config.enabled_embedding, parent=self)
            self._toggle_label.setBuddy(self.toggle)
            self.toggle.toggled.connect(self._toggle)
            row = line()
            row.addWidget(self._toggle_label, 1)
            row.addWidget(self.toggle)
            layout.addLayout(row)
        self.combo = ComboBox(size="lg", parent=self)
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._title, combo = field(self, self.combo)
        layout.addLayout(combo)
        self.retranslate_ui()
        self.combo.currentIndexChanged.connect(self._choose)

    def retranslate_ui(self) -> None:
        """同步各项名称。翻译未设置状态时不写回实例。"""
        if self._embedding:
            text = tr("dialog_llm_settings", "detail.default_model.embedding_enable")
            self._toggle_label.setText(text)
            self.toggle.setAccessibleName(text)
            self._title.setText(tr("dialog_llm_settings", "detail.default_model.embedding"))
        else:
            self._title.setText(tr("settings", "models.default"))
        self.combo.setAccessibleName(self._title.text())
        self.refresh()

    def refresh(self) -> None:
        """基于草稿重建选项，隐藏或停用时仅清除被明确移除的默认项。"""
        config = self._draft.config
        selected = config.embedding_model if self._embedding else config.chat_model
        ids = self._draft.models.default_ids(embedding=self._embedding)
        if selected and selected not in ids:
            ids.append(selected)
        with QSignalBlocker(self.combo):
            self.combo.clear()
            self.combo.addItem(tr("dialog_llm_settings", "detail.default_model.unset"), "")
            for model_id in ids:
                self.combo.addItem(model_id, model_id)
            self.combo.setCurrentIndex(max(0, self.combo.findData(selected)))
        self.combo.setEnabled(not self._embedding or config.enabled_embedding)

    @Slot(bool)
    def _toggle(self, enabled: bool) -> None:
        self._draft.config.enabled_embedding = enabled
        self.combo.setEnabled(enabled)

    @Slot(int)
    def _choose(self, index: int) -> None:
        if index < 0:
            return
        selected = self.combo.itemData(index)
        if self._embedding:
            self._draft.config.embedding_model = selected
        else:
            self._draft.config.chat_model = selected
