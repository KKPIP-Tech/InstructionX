"""行内提供商编辑器，维护界面与单份草稿的连接，不负责写配置。"""

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import QDialog, QFrame, QWidget

from core.i18n import tr
from core.llm.provider_draft import DraftIssue, DraftValidationError, ProviderDraft
from core.llm.provider_probe import ProbeResult, ProbeStatus
from InstructionX_UIKit import set_property
from ui.dialog.llm_settings import HealthCheckDialog
from ..common import ROW_PADDING, action_button, label
from .controls import IconAction, column, divider, line
from .defaults import ModelDefaults
from .fields import InstanceFields, TemplateChooser
from .models import ModelSection
from .probe import ModelProbe, ProbeAction
from .prompts import confirm, show_failure
from .sync import ModelSyncDialog


class ProviderEditor(QFrame):
    """组合实例、模型、默认项与高级设置。对外只暴露一份未保存的草稿。"""

    template_requested = Signal(object)
    reveal = Signal(QWidget)
    busy_changed = Signal(bool)

    def __init__(self, draft: ProviderDraft, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("providerEditor")
        self.draft = draft
        self.probe = ModelProbe(self)
        self._remote = not draft.preset or bool(draft.preset.models_endpoint_path)
        self._layout = column(self)
        self._layout.setContentsMargins(*([ROW_PADDING] * 4))
        self.chooser = None
        if draft.is_new:
            self.chooser = TemplateChooser(draft.preset, self)
            self.chooser.requested.connect(self.template_requested)
            self._layout.addWidget(self.chooser)
        self.fields = InstanceFields(draft, self)
        self._layout.addWidget(self.fields)
        self.status = label(self, secondary=True)
        self.status.setObjectName("providerFeedback")
        self.status.setAccessibleName(tr("settings", "providers.check"))
        self._layout.addWidget(self.status)
        self._layout.addWidget(divider(self))
        self.models = ModelSection(draft.models, self)
        self._layout.addWidget(self.models)
        self.default = ModelDefaults(draft, self)
        self._layout.addWidget(self.default)
        self._build_advanced()
        self._connect()
        self._configure_actions()
        self.retranslate_ui()

    def _build_advanced(self) -> None:
        self._layout.addWidget(divider(self))
        self.advanced = IconAction("nav-arrow-right", self, disclosure=True)
        self._layout.addWidget(self.advanced, 0, Qt.AlignmentFlag.AlignLeft)
        self.options = QWidget(self)
        layout = column(self.options)
        if self.draft.preset:
            layout.addWidget(self.fields.address_box)
        self.embedding = ModelDefaults(self.draft, self.options, embedding=True)
        layout.addWidget(self.embedding)
        commands = line()
        self.sync = action_button(self.options)
        self.health = action_button(self.options)
        commands.addWidget(self.sync)
        commands.addWidget(self.health)
        commands.addStretch(1)
        layout.addLayout(commands)
        self._layout.addWidget(self.options)
        self.options.hide()
        self.advanced.toggled.connect(self.options.setVisible)

    def _connect(self) -> None:
        self.fields.connection_changed.connect(self.invalidate)
        self.fields.model_source_changed.connect(self._reload_models)
        self.fields.check.clicked.connect(self._check)
        self.models.fetch.clicked.connect(self._fetch)
        self.models.changed.connect(self._refresh_defaults)
        self.sync.clicked.connect(self._sync)
        self.health.clicked.connect(self._health)
        self.probe.completed.connect(self._complete)

    def _configure_actions(self) -> None:
        """没有模型列表接口的预设直接使用内置目录，不显示无法执行的操作。"""
        self.fields.check.setVisible(self._remote)
        self.models.fetch.setVisible(self._remote)
        self.sync.setVisible(self._remote)

    def retranslate_ui(self) -> None:
        """更新可见文案并保留草稿与折叠状态。"""
        if self.chooser:
            self.chooser.retranslate_ui()
        self.fields.retranslate_ui()
        self.models.retranslate_ui()
        self.default.retranslate_ui()
        self.embedding.retranslate_ui()
        self.advanced.setText(tr("settings", "providers.advanced"))
        self.sync.setText(tr("dialog_llm_settings", "sync.title"))
        self.health.setText(tr("dialog_llm_settings", "health.title"))
        if not self.probe.busy:
            self._show_status()

    @Slot()
    def _refresh_defaults(self) -> None:
        self.default.refresh()
        self.embedding.refresh()

    @Slot()
    def _reload_models(self) -> None:
        self.models.reload()
        self._refresh_defaults()

    def _show_status(self, text: str = "", *, error: bool = False) -> None:
        if not text and not self._remote:
            text = tr("settings", "models.catalog")
        self.status.setText(text)
        set_property(self.status, "problem", error)
        self.status.setVisible(bool(text))
        if text and self.isVisible():
            self.reveal.emit(self.status)

    def report_issue(self, issue: DraftIssue) -> None:
        """用本地化反馈标明校验失败的字段。"""
        messages = {
            DraftIssue.NAME: tr("dialog_llm_settings", "editor.warn.name_required"),
            DraftIssue.ADDRESS: tr("settings", "providers.bad_url"),
            DraftIssue.KEY: tr("settings", "providers.bad_key"),
            DraftIssue.REENTER: tr("settings", "providers.reenter"),
            DraftIssue.UNSUPPORTED: tr("settings", "models.catalog"),
        }
        if issue == DraftIssue.ADDRESS and self.draft.preset:
            self.advanced.setChecked(True)
        self._show_status(messages[issue], error=True)
        self.fields.locate_issue(issue)

    @Slot()
    def invalidate(self) -> None:
        """丢弃当前请求或检测状态，供切换凭据、关闭和取消使用。"""
        self.probe.cancel()
        self._set_busy(False)
        self._show_status()

    def _set_busy(self, busy: bool) -> None:
        for button in (self.fields.check, self.models.fetch, self.sync, self.health):
            button.setEnabled(not busy)
        self.busy_changed.emit(busy)

    @Slot()
    def _check(self) -> None:
        self._request(ProbeAction.CHECK)

    @Slot()
    def _fetch(self) -> None:
        self._request(ProbeAction.FETCH)

    @Slot()
    def _sync(self) -> None:
        self._request(ProbeAction.SYNC)

    def _request(self, action: ProbeAction) -> None:
        """请求基于固定副本。检测不改模型，获取仅暂存，同步需先确认差异。"""
        if self.probe.busy:
            return
        try:
            snapshot = self.draft.request_snapshot()
        except DraftValidationError as error:
            self.report_issue(error.issue)
            return
        self._set_busy(True)
        self._show_status(tr("dialog_llm_settings", "detail.check.status_checking")
                          if action == ProbeAction.CHECK
                          else tr("dialog_llm_settings", "detail.refresh.status_busy"))
        self.probe.start(action, self.draft.instance_id, snapshot)

    @Slot(object, object)
    def _complete(self, action: ProbeAction, result: ProbeResult) -> None:
        """仅当前代次的回包会进入这里。失败时保留之前的模型与默认项。"""
        self._set_busy(False)
        errors = {
            ProbeStatus.AUTH: tr("settings", "probe.auth"),
            ProbeStatus.TIMEOUT: tr("settings", "probe.timeout"),
            ProbeStatus.UNSUPPORTED: tr("settings", "probe.unsupported"),
            ProbeStatus.INVALID: tr("settings", "probe.invalid"),
            ProbeStatus.FAILED: tr("settings", "probe.failed"),
        }
        if result.status != ProbeStatus.OK:
            self._show_status(errors[result.status], error=True)
            return
        count = len(result.models)
        if action == ProbeAction.CHECK:
            self._show_status(tr("dialog_llm_settings", "detail.check.status_ok", count=count))
        elif action == ProbeAction.FETCH:
            self.draft.models.stage_fetched(list(result.models))
            self._reload_models()
            self.models.expand.setChecked(True)
            self._show_status(tr("settings", "probe.fetched", count=count))
        else:
            self._show_status()
            self._preview_sync(result)

    def _preview_sync(self, result: ProbeResult) -> None:
        """读取远端结果后单独预览，取消或关闭时不产生副作用。"""
        dialog = ModelSyncDialog(self.draft.models, list(result.models), self)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                dialog.apply_to(self.draft.models)
                self._reload_models()
                self.models.expand.setChecked(True)
        except ValueError as error:
            show_failure(self, tr("settings", "models.invalid"), error)
        finally:
            dialog.deleteLater()

    @Slot()
    def _health(self) -> None:
        """检查已启用模型前提示请求数量。所有检查只使用本次快照。"""
        entries = [entry for entry in self.draft.models.entries() if entry.get("enabled", True)]
        if not entries:
            self._show_status(tr("dialog_llm_settings", "detail.health.no_models"), error=True)
            return
        try:
            snapshot = self.draft.connection_snapshot()
        except DraftValidationError as error:
            self.report_issue(error.issue)
            return
        question = tr("settings", "probe.health", count=len(entries))
        if not confirm(self, question, tr("dialog_llm_settings", "detail.check.button")):
            return
        dialog = HealthCheckDialog(self.draft.instance_id, snapshot.name, entries, self, snapshot=snapshot)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
