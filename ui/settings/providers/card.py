"""提供商列表中的只读摘要。状态仅反映必填字段，不执行网络检查。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QWidget

from core.i18n import tr
from core.llm.config import ProviderConfig
from core.llm.provider_draft import is_configured
from ..common import PAGE_SPACING, ROW_HEIGHT, ROW_PADDING, action_button
from .controls import CompactName, line

_DOT_SIZE = 8
_STATUS_GAP = 6


class ProviderCard(QFrame):
    """显示单个现有实例的名称、配置完整性和操作，始终以实例 ID 选择。"""

    edit_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, instance_id: str, config: ProviderConfig, parent: QWidget):
        super().__init__(parent)
        self.instance_id = instance_id
        self.setObjectName("settingsRow")
        self.setMinimumHeight(ROW_HEIGHT)
        self._ready = is_configured(config)
        self._chat_off = not config.enabled_chat
        self._name = CompactName(config.name or instance_id, self)
        self._name.setObjectName("settingsRowTitle")
        self._name.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self._custom = QLabel(self)
        self._custom.setObjectName("providerTag")
        self._custom.setVisible(not config.preset_id)
        self._dot = QFrame(self)
        self._dot.setFixedSize(_DOT_SIZE, _DOT_SIZE)
        self._dot.setObjectName("providerReady" if self._ready else "providerIncomplete")
        self._state = QLabel(self)
        self._state.setObjectName("providerState")
        self._state.setWordWrap(True)
        self._state.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.edit = action_button(self)
        self.delete = action_button(self)
        self.delete.setObjectName("providerDanger")
        self._arrange()
        self.retranslate_ui()
        self.edit.clicked.connect(self._edit)
        self.delete.clicked.connect(self._delete)

    def _arrange(self) -> None:
        layout = line()
        self.setLayout(layout)
        layout.setContentsMargins(ROW_PADDING, PAGE_SPACING, PAGE_SPACING, PAGE_SPACING)
        layout.setSpacing(_STATUS_GAP)
        layout.addWidget(self._name)
        layout.addWidget(self._custom, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._dot)
        layout.addWidget(self._state)
        layout.addStretch(1)
        layout.addWidget(self.edit)
        layout.addWidget(self.delete)

    def _edit(self) -> None:
        self.edit_requested.emit(self.instance_id)

    def _delete(self) -> None:
        self.delete_requested.emit(self.instance_id)

    def retranslate_ui(self) -> None:
        """同步操作和不依赖色彩识别的状态文字。"""
        self._custom.setText(tr("dialog_llm_settings", "detail.badge.custom"))
        status = tr("settings", "providers.ready") if self._ready else tr("settings", "providers.pending")
        if self._chat_off:
            status = tr("settings", "providers.off", state=status)
        self._state.setText(status)
        self._state.setToolTip(tr("settings", "providers.ready.note"))
        self._state.setTextFormat(Qt.TextFormat.PlainText)
        self.edit.setText(tr("settings", "providers.edit"))
        self.delete.setText(tr("common", "delete"))
        for button in (self.edit, self.delete):
            button.setAccessibleName(f"{button.text()} · {self._name.accessibleName()}")
