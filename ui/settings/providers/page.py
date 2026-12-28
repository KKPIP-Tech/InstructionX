"""设置中心的提供商列表、单行编辑与保存边界。"""

from PySide6.QtCore import QTimer, Qt, Slot
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from core.i18n import get_language_manager, tr
from core.llm.catalog import PROVIDER_PRESETS, ProviderPreset
from core.llm.config import LLMConfig, ProviderConflictError
from core.llm.exceptions import ConfigurationError
from core.llm.provider_draft import DraftValidationError, ProviderDraft
from InstructionX_UIKit.components import LineEdit
from utils.logging_tools import LoggerManager, get_name
from ..common import PAGE_MARGIN, PAGE_SPACING, PageBody, action_button, label
from .card import ProviderCard
from .controls import IconAction, column, line
from .editor import ProviderEditor
from .prompts import Button, confirm, leave_choice, show_failure

_ADD_HEIGHT = 50
_ACTION_WIDTH = 82
_LOAD_ERRORS = (ConfigurationError, OSError, ValueError, TypeError, AttributeError, KeyError)


class ProviderPage(QWidget):
    """一份列表至多展开一个草稿，保存、放弃和继续编辑在各出口保持一致。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.store: LLMConfig | None = None
        self._version = -1
        self._search_index: dict[str, str] = {}
        self.cards: dict[str, ProviderCard] = {}
        self.editor: ProviderEditor | None = None
        self._layout = column(self)
        self._layout.setSpacing(0)
        self.body = PageBody(self)
        self._layout.addWidget(self.body, 1)
        self._build_list()
        self._build_footer()
        self._load()
        get_language_manager().language_changed.connect(self.retranslate_ui)

    def _build_list(self) -> None:
        parent = self.body.content
        self.find = IconAction("search", parent)
        title = line()
        self.body.rows.removeWidget(self.body.heading)
        title.addWidget(self.body.heading, 1)
        title.addWidget(self.find)
        self.body.rows.insertLayout(0, title)
        self.search = LineEdit(clearable=True, size="lg", parent=parent)
        self.search.hide()
        self.find.clicked.connect(self._toggle_search)
        self.search.textChanged.connect(self._filter)
        self.body.rows.addWidget(self.search)
        self.message = label(parent, secondary=True)
        self.body.rows.addWidget(self.message)
        self.retry = action_button(parent)
        self.retry.clicked.connect(self._load)
        self.body.rows.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignLeft)
        self._list = QVBoxLayout()
        self._list.setSpacing(PAGE_SPACING)
        self.body.rows.addLayout(self._list)
        self.add = action_button(parent)
        self.add.setObjectName("providerAdd")
        self.add.setMinimumHeight(_ADD_HEIGHT)
        self.add.clicked.connect(self._add)
        self.body.rows.addWidget(self.add)
        self.body.rows.addStretch(1)

    def _build_footer(self) -> None:
        """编辑操作始终位于主滚动区之外，长列表无需滚至末尾才能保存。"""
        self.footer = QFrame(self)
        self.footer.setObjectName("providerFooter")
        row = line()
        self.footer.setLayout(row)
        row.setContentsMargins(PAGE_MARGIN, PAGE_SPACING, PAGE_MARGIN, PAGE_SPACING)
        self.cancel = action_button(self.footer)
        self.save = action_button(self.footer, "primary")
        self.cancel.clicked.connect(self.discard)
        self.save.clicked.connect(self._save)
        row.addStretch(1)
        for button in (self.cancel, self.save):
            button.setMinimumWidth(_ACTION_WIDTH)
            row.addWidget(button)
        self._layout.addWidget(self.footer)
        self.footer.hide()

    @Slot()
    def _load(self) -> None:
        """配置损坏时仅允许重试，不用空列表覆盖用户文件。"""
        try:
            self.store = LLMConfig()
            self._reload()
        except _LOAD_ERRORS as error:
            self.store = None
            self._clear_cards()
            LoggerManager().error(get_name(), f"读取提供商设置失败，类别={type(error).__name__}")
        self.retranslate_ui()

    def _clear_cards(self) -> None:
        for card in self.cards.values():
            self._list.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards.clear()
        self._search_index.clear()

    def _reload(self) -> None:
        """仅在列表模式下重读已提交快照，顺序相同的实例按原有顺序展示。"""
        self._clear_cards()
        self._version = self.store.version
        providers = self.store.get_all_providers()
        for key, config in sorted(providers.items(), key=lambda pair: pair[1].order):
            card = ProviderCard(key, config, self.body.content)
            card.edit_requested.connect(self._edit)
            card.delete_requested.connect(self._delete)
            self._list.addWidget(card)
            self.cards[key] = card
        self._filter()

    def showEvent(self, event: QShowEvent) -> None:
        """返回该页时同步外部变化，保留正在编辑的草稿以便保存时检测冲突。"""
        super().showEvent(event)
        if self.store and not self.editor and self.store.version != self._version:
            self._load()

    @Slot()
    def retranslate_ui(self) -> None:
        """更新现有列表及表单，避免语言切换导致未保存输入丢失。"""
        self.body.set_header(tr("settings", "providers.title"), tr("settings", "providers.note"))
        self.find.describe(tr("dialog_llm_settings", "list.search_placeholder"))
        self.search.setPlaceholderText(tr("settings", "providers.find"))
        self.add.setText(tr("settings", "providers.add"))
        self.cancel.setText(tr("common", "cancel"))
        self.save.setText(tr("common", "save"))
        self.retry.setText(tr("common", "retry"))
        for card in self.cards.values():
            card.retranslate_ui()
        if self.editor:
            self.editor.retranslate_ui()
        self._filter()

    @Slot()
    def _toggle_search(self) -> None:
        if self.search.isHidden():
            self.search.show()
            self.search.setFocus()
        else:
            self.search.clear()
            self.search.hide()

    def _terms(self, key: str) -> str:
        """仅在用户搜索时读取缓存；检索字段从不包含密钥和请求地址。"""
        if key not in self._search_index:
            draft = ProviderDraft.edit(self.store, key)
            names = [key, draft.config.name, draft.config.preset_id or ""]
            if draft.preset:
                names.append(draft.preset.display_name)
            for row in draft.models.entries():
                names.extend((row["id"], str(row.get("name") or "")))
            self._search_index[key] = "\n".join(names).casefold()
        return self._search_index[key]

    @Slot()
    def _filter(self) -> None:
        term = self.search.text().strip().casefold()
        active = self.editor.draft if self.editor else None
        matched = False
        for key, card in self.cards.items():
            visible = not term or term in self._terms(key)
            matched |= visible
            card.setVisible(visible and (not active or key != active.instance_id))
        self.find.setVisible(bool(self.cards))
        self.find.setEnabled(not self.editor)
        self.search.setEnabled(not self.editor)
        self.add.setVisible(bool(self.store) and not (active and active.is_new))
        self.retry.setVisible(self.store is None)
        failed = self.store is None
        self.message.setVisible(failed or (bool(term) and not matched and not self.editor))
        self.message.setText(tr("settings", "providers.read_error") if failed
                             else tr("settings", "providers.no_match"))

    @Slot()
    def _add(self) -> None:
        if self.try_leave():
            preset = next(iter(PROVIDER_PRESETS.values()))
            self._begin(ProviderDraft.create(self.store, preset))

    @Slot(str)
    def _edit(self, key: str) -> None:
        if not self.try_leave():
            return
        try:
            self._begin(ProviderDraft.edit(self.store, key))
        except _LOAD_ERRORS as error:
            show_failure(self, tr("settings", "providers.read_error"), error)
            self._load()

    @Slot(object)
    def _change_template(self, preset: ProviderPreset | None) -> None:
        """更换模板只在新建时可用。用户确认放弃之前绝不复用上一份密钥。"""
        if not self.editor or not self.editor.draft.is_new:
            return
        if self.editor.draft.dirty and not confirm(
            self, tr("settings", "providers.reset"), tr("settings", "providers.discard")
        ):
            self.editor.chooser.retranslate_ui()
            return
        self._remove_editor()
        self._begin(ProviderDraft.create(self.store, preset))

    def _begin(self, draft: ProviderDraft) -> None:
        """以行内编辑器替换目标卡片，模板变化时保留所在行位置。"""
        editor = ProviderEditor(draft, self.body.content)
        self.editor = editor
        editor.template_requested.connect(self._change_template)
        editor.reveal.connect(self.body.ensureWidgetVisible)
        editor.busy_changed.connect(self.save.setDisabled)
        self.save.setEnabled(True)
        index = self._list.count() if draft.is_new else self._list.indexOf(self.cards[draft.instance_id])
        self._list.insertWidget(index, editor)
        self.footer.show()
        self._filter()
        editor.show()
        QTimer.singleShot(0, self._position_editor)

    @Slot()
    def _position_editor(self) -> None:
        """较长表单进入时显示其开头，避免滚动至编辑卡片中央。"""
        if self.editor:
            top = self.editor.y()
            scroll = self.body.verticalScrollBar()
            scroll.setValue(max(0, top - PAGE_SPACING))
            target = self.editor.chooser.mode if self.editor.chooser else self.editor.fields.name
            target.setFocus()

    def _remove_editor(self) -> None:
        """清理旧编辑器，先失效其任务，再释放控件。"""
        editor, self.editor = self.editor, None
        editor.hide()
        editor.invalidate()
        self._list.removeWidget(editor)
        editor.deleteLater()
        self.footer.hide()

    @Slot()
    def discard(self) -> None:
        """取消本次编辑并回到原行，未提交的密钥和模型不写入配置。"""
        if not self.editor:
            return
        key = self.editor.draft.instance_id
        self._remove_editor()
        if self.store.version != self._version:
            self._load()
        else:
            self._filter()
        card = self.cards.get(key)
        target = card.edit if card and not card.isHidden() else self.add
        target.setFocus()

    def try_leave(self) -> bool:
        """切换实例、分类或关闭窗口前询问脏草稿，返回是否允许离开。"""
        if self.editor and self.editor.draft.dirty:
            choice = leave_choice(self)
            if choice == Button.Save:
                return self._save()
            if choice != Button.Discard:
                return False
        self.discard()
        return True

    @Slot()
    def _save(self) -> bool:
        """保存成功才关闭表单。配置已提交但缓存失败时单独提示。"""
        if not self.editor:
            return False
        try:
            cached = self.editor.draft.save()
        except DraftValidationError as error:
            self.editor.report_issue(error.issue)
            return False
        except ProviderConflictError as error:
            show_failure(self, tr("settings", "providers.conflict"), error)
            return False
        except _LOAD_ERRORS as error:
            show_failure(self, tr("settings", "providers.write_error"), error)
            return False
        self.search.clear()
        self.discard()
        if not cached:
            show_failure(self, tr("settings", "providers.cache_error"))
        return True

    @Slot(str)
    def _delete(self, key: str) -> None:
        """按 ID 删除指定实例，确认框之后再次校验快照，避免误删并发修改。"""
        if not self.try_leave():
            return
        try:
            draft = ProviderDraft.edit(self.store, key)
            name = draft.config.name or key
            message = tr("dialog_llm_settings", "detail.delete_provider.message", name=name)
            if not confirm(self, message, tr("common", "delete")):
                return
            if not draft.delete():
                show_failure(self, tr("settings", "providers.cache_error"))
        except (KeyError, ProviderConflictError) as error:
            show_failure(self, tr("settings", "providers.conflict"), error)
        except _LOAD_ERRORS as error:
            show_failure(self, tr("settings", "providers.write_error"), error)
        self._load()
