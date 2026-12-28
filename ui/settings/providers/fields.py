"""提供商模板选择、实例信息和凭据编辑。只修改当前草稿。"""

from PySide6.QtCore import QSignalBlocker, Qt, Signal, Slot
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from core.i18n import tr
from core.llm.catalog import COMPATIBLE_PRESETS, PROVIDER_PRESETS, ProviderPreset
from core.llm.provider_draft import DraftIssue, ProviderDraft, requires_key
from InstructionX_UIKit.components import ComboBox, LineEdit, SegmentedControl, Switch
from ..common import action_button, label
from .controls import CompactName, IconAction, column, field, line

_PRESET = 0
_CUSTOM = 1
_PRESET_WIDTH = 330
_PRESETS = tuple(PROVIDER_PRESETS.values()) + tuple(COMPATIBLE_PRESETS.values())


class TemplateChooser(QWidget):
    """新建时选择一个已有协议支持的预设或自定义兼容 API。"""

    requested = Signal(object)

    def __init__(self, preset: ProviderPreset | None, parent: QWidget):
        super().__init__(parent)
        self._preset = preset
        layout = column(self)
        self.mode = SegmentedControl(size="lg", parent=self)
        self.preset = ComboBox(size="lg", parent=self)
        self.preset.setMaximumWidth(_PRESET_WIDTH)
        for item in _PRESETS:
            self.preset.addItem(item.display_name, item.preset_id)
        self.preset.setVisible(preset is not None)
        layout.addWidget(self.mode, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.preset)
        self.retranslate_ui()
        self.mode.currentChanged.connect(self._choose_mode)
        self.preset.currentIndexChanged.connect(self._choose_preset)

    def retranslate_ui(self) -> None:
        """复原当前草稿的模板选择，不跨模板传递已输入的凭据。"""
        self.mode.set_items([tr("settings", "providers.preset"), tr("settings", "providers.custom")], emit=False)
        self.mode.set_current(_PRESET if self._preset else _CUSTOM, animate=False, emit=False)
        self.preset.setAccessibleName(tr("settings", "providers.preset"))
        with QSignalBlocker(self.preset):
            self.preset.setCurrentIndex(_PRESETS.index(self._preset) if self._preset else 0)

    @Slot(int)
    def _choose_mode(self, index: int) -> None:
        self.requested.emit(_PRESETS[0] if index == _PRESET else None)

    @Slot(int)
    def _choose_preset(self, index: int) -> None:
        if index >= 0:
            self.requested.emit(_PRESETS[index])


class InstanceFields(QWidget):
    """管理实例的连接信息。已存密钥从不写入控件，清除操作可以撤销。"""

    connection_changed = Signal()
    model_source_changed = Signal()

    def __init__(self, draft: ProviderDraft, parent: QWidget):
        super().__init__(parent)
        self.draft = draft
        self._cleared = False
        self._layout = column(self)
        self.name = LineEdit(draft.config.name, size="lg", parent=self)
        self._name_label, name = field(self, self.name)
        self.chat = Switch(checked=draft.config.enabled_chat, parent=self)
        self._chat_label = label(self, secondary=True)
        self._chat_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self._chat_label.setBuddy(self.chat)
        self._layout.addLayout(self._header())
        self._layout.addLayout(name)
        self.address_box = self._build_address()
        if not draft.preset:
            self._layout.addWidget(self.address_box)
        self._build_key()
        self.retranslate_ui()
        self.name.textChanged.connect(self._rename)
        self.address.textChanged.connect(self._set_address)
        self.key.textChanged.connect(self._type_key)
        self.chat.toggled.connect(self._toggle_chat)

    def _header(self) -> QHBoxLayout:
        row = line()
        self._title = CompactName("", self)
        self._title.setObjectName("settingsRowTitle")
        row.addWidget(self._title, 1)
        row.addWidget(self._chat_label)
        row.addWidget(self.chat)
        return row

    def _build_address(self) -> QWidget:
        """预设地址放入高级设置，自定义地址直接显示在密钥之前。"""
        box = QWidget(self)
        self.address = LineEdit(self.draft.config.base_url, size="lg", parent=box)
        self.reset = action_button(box)
        self.reset.setVisible(self.draft.preset is not None)
        self.reset.clicked.connect(self._reset_address)
        self._address_label, layout = field(box, self.address, self.reset)
        column(box).addLayout(layout)
        return box

    def _build_key(self) -> None:
        self.key = LineEdit(size="lg", parent=self)
        self.key.set_password_mode(True, toggleable=False)
        self.clear_key = IconAction("trash", self)
        self.restore_key = IconAction("undo", self)
        self.clear_key.clicked.connect(self._clear_key)
        self.restore_key.clicked.connect(self._restore_key)
        self.check = action_button(self)
        self._key_label, layout = field(self, self.key, self.clear_key, self.restore_key, self.check)
        self._layout.addLayout(layout)

    def retranslate_ui(self) -> None:
        """本地化输入项并根据凭据状态设置占位文案。"""
        self._refresh_title()
        self._name_label.setText(tr("settings", "providers.name"))
        self._chat_label.setText(tr("settings", "providers.chat"))
        self.chat.setAccessibleName(self._chat_label.text())
        self._address_label.setText(tr("settings", "providers.address"))
        preset = self.draft.preset
        self.address.setPlaceholderText(preset.default_base_url if preset else tr("settings", "providers.url_hint"))
        self.reset.setText(tr("dialog_llm_settings", "detail.reset_button"))
        self.reset.setToolTip(tr("dialog_llm_settings", "detail.reset_tooltip"))
        self._key_label.setText(tr("dialog_llm_settings", "detail.field.api_key"))
        self.check.setText(tr("settings", "providers.check"))
        self.clear_key.describe(tr("settings", "providers.clear_key"))
        self.restore_key.describe(tr("settings", "providers.restore_key"))
        self._update_key_hint()

    def _refresh_title(self) -> None:
        if self.draft.is_new:
            title = tr("dialog_llm_settings", "editor.title_create")
        else:
            title = self.draft.config.name.strip() or self.draft.instance_id
        self._title.set_name(title)

    def _update_key_hint(self) -> None:
        saved = self.draft.has_saved_key
        self.clear_key.setVisible(saved and not self._cleared)
        self.restore_key.setVisible(self._cleared)
        if self._cleared:
            hint = tr("settings", "providers.key_removed")
        elif saved:
            hint = tr("settings", "providers.key_saved")
        elif requires_key(self.draft.config):
            hint = tr("settings", "providers.key_required")
        else:
            hint = tr("settings", "providers.key_optional")
        self.key.setPlaceholderText(hint)

    @Slot(str)
    def _rename(self, value: str) -> None:
        self.draft.config.name = value
        self._refresh_title()
        self.name.set_error(False)

    @Slot(bool)
    def _toggle_chat(self, enabled: bool) -> None:
        self.draft.config.enabled_chat = enabled

    @Slot(str)
    def _set_address(self, value: str) -> None:
        previous = self.draft.models.source
        self.draft.config.base_url = value.strip()
        self.address.set_error(False)
        self.connection_changed.emit()
        if self.draft.models.source != previous:
            self.model_source_changed.emit()

    @Slot()
    def _reset_address(self) -> None:
        if self.draft.preset:
            self.address.setText(self.draft.preset.default_base_url)

    @Slot(str)
    def _type_key(self, value: str) -> None:
        """留空时沿用原密钥，清除按钮另行提交明确的删除意图。"""
        previous = self.draft.models.source
        replacement = value.strip()
        self.draft.set_key(replacement if replacement or self._cleared else None)
        self.key.set_error(False)
        self.connection_changed.emit()
        if self.draft.models.source != previous:
            self.model_source_changed.emit()

    @Slot()
    def _clear_key(self) -> None:
        self._set_clear_state(True)

    @Slot()
    def _restore_key(self) -> None:
        self._set_clear_state(False)

    def _set_clear_state(self, cleared: bool) -> None:
        self._cleared = cleared
        with QSignalBlocker(self.key):
            self.key.clear()
        self._type_key("")
        self._update_key_hint()

    def locate_issue(self, issue: DraftIssue) -> None:
        """为校验失败的字段标红并定位焦点。"""
        target = {DraftIssue.NAME: self.name, DraftIssue.ADDRESS: self.address}.get(issue, self.key)
        target.set_error(True)
        target.setFocus()
