"""在主窗口组装命令表、工作区目标与异步结果投递。"""

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import replace
from functools import partial
from weakref import ReferenceType, ref

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from PySide6.QtWidgets import QMenu
from shiboken6 import isValid

from InstructionX_UIKit.components import Notification
from core.commands.builtins import SAVE, SKILLS_PANEL
from core.commands.editor import BindingDraft, EditError
from core.commands.policy import Problem
from core.commands.preferences import ShortcutStore
from core.commands.registry import CommandRegistry
from core.commands.runner import Callbacks, CommandRunner, Refusal, Target
from core.i18n import tr
from core.interfaces.i_data_provider import IDataProvider
from core.interfaces import CommandResult, CommandStatus
from core.observability.sanitize import sanitize_text
from ui.shortcuts.actions import WindowActions
from ui.shortcuts.catalog import Catalog
from ui.shortcuts.chords import ChordDispatcher
from ui.shortcuts.codec import native, parse
from ui.shortcuts.configuration import ShortcutConfiguration
from ui.shortcuts.desktop import DesktopKeys
from ui.shortcuts.focus import WindowFocus
from ui.shortcuts.mount import WorkspaceMount
from ui.shortcuts.workspace_menu import WorkspaceMenu
from utils.logging_tools import LoggerManager, get_name


def _send(receiver: ReferenceType["ShortcutService"], *args: object) -> None:
    """仅持有 Qt 接收方弱引用，工作线程不访问窗口状态。退出后投递自然失效。"""
    service = receiver()
    if service is None or not isValid(service):
        return
    try:
        if args:
            service.completed.emit(*args)
        else:
            service.changed.emit()
    except RuntimeError:
        # emit 与窗口析构可以并发。只有接收方确实已被释放时才能忽略。
        if isValid(service):
            raise


class ShortcutService(QObject):
    """每个窗口一个服务。命令后端在插件加载前就绪，只有挂载后才开放执行。"""

    changed = Signal()
    catalog_changed = Signal()
    availability_changed = Signal()
    panel_hint_changed = Signal(str)
    completed = Signal(object, str, object)

    def __init__(self, actions: WindowActions) -> None:
        super().__init__(actions.window)
        self.actions = actions
        self.menu: WorkspaceMenu | None = None
        self.focus = WindowFocus(self, actions)
        self.focus.ambiguity.connect(self._ambiguous)
        self._closed = False
        self._refreshing = False
        self._notice: Notification | None = None
        post = partial(_send, ref(self))
        self.registry = CommandRegistry(post)
        self.catalog = Catalog(actions, self.registry)
        self.configuration = ShortcutConfiguration(actions, self.catalog, self.registry)
        self.desktop = DesktopKeys(self)
        self.desktop.updated.connect(self._desktop_changed)
        self.mount = WorkspaceMount(self, self.registry)
        self.chords = ChordDispatcher(self.focus, self.mount, self.catalog, self.registry, self.configuration)
        callbacks = Callbacks(self.mount.root_for, self.refresh, post, self._feedback, self._log_error)
        self.runner = CommandRunner(self.registry, callbacks)
        self.completed.connect(self._complete, Qt.ConnectionType.QueuedConnection)
        self.changed.connect(self.refresh)
        self.mount.changed.connect(self._mount_changed)
        self.catalog_changed.connect(self._sync_panel_hint)
        actions.window.destroyed.connect(self._stop)

    @Slot()
    def _ambiguous(self) -> None:
        """Qt 明确报告歧义后暂停该入口，仍保留菜单和其他备选。"""
        LoggerManager().warning(get_name(), "窗口与本地操作的快捷键有歧义，已让出重合按键")
        self.availability_changed.emit()
        Notification.info(self.actions.window, tr("shortcuts", "title"), tr("shortcuts", "ambiguous"))

    def load_preferences(self, provider: Callable[[], IDataProvider]) -> None:
        """配置读取失败时仍启用默认键，原因保留给设置页。"""
        self.chords.cancel()
        self.configuration.load(ShortcutStore(provider, parse))
        self.desktop.check(self.catalog.policy)
        self.refresh()
        self.catalog_changed.emit()

    @Slot()
    def _desktop_changed(self) -> None:
        """桌面快照更新时只更新可用键，不改写配置。已保存但冲突的按键可在设置中查看。"""
        if self._closed:
            return
        if self.desktop.pending:
            self.availability_changed.emit()
            return
        self.catalog.policy = replace(self.catalog.policy, occupied=self.desktop.occupied)
        self.retranslate()

    def apply(self, draft: BindingDraft) -> None:
        """应用设置并通知依赖者。失败保留原草稿并将校验或存储异常交给设置页。"""
        self.chords.cancel()
        if self.desktop.pending:
            raise EditError(Problem.STALE)
        try:
            self.configuration.apply(draft, self._install)
            self.focus.reset()
        finally:
            # 安装期间的插件卸载、切页或条件刷新需在发布完成后统一重算。
            QTimer.singleShot(0, self, self.refresh)
        self.catalog_changed.emit()

    def primary(self, command_id: str) -> str:
        """返回窗口命令的首个有效展示键，不把临时焦点避让当成永久解绑。"""
        bindings = self.catalog.keymap.scene(None).get(command_id, ())
        return native(bindings[0]) if bindings else ""

    @Slot()
    def _sync_panel_hint(self) -> None:
        self.panel_hint_changed.emit(self.primary(SKILLS_PANEL))

    def attach(self, edit: QMenu) -> None:
        """接入已有编辑菜单，保留其他框架动作的身份和顺序。"""
        self.menu = WorkspaceMenu(edit, self.actions)
        self.menu.requested.connect(self._action_requested)
        edit.aboutToShow.connect(self.chords.cancel)
        edit.aboutToShow.connect(self.refresh)
        self.refresh()

    @Slot(object)
    def _action_requested(self, target: Target) -> None:
        if not self._closed and not self.configuration.applying and self.actions.window.isVisible():
            self.runner.dispatch(target, "action")

    @Slot(object, str, object)
    def _complete(self, target: Target, request: str, future: Future[CommandResult]) -> None:
        self.runner.complete(target, request, future)

    @Slot()
    def _mount_changed(self) -> None:
        if self._notice is not None and isValid(self._notice):
            self._notice.close()
        self._notice = None
        self.focus.reset()
        self.refresh()

    @Slot()
    def refresh(self) -> None:
        """只核验当前页面。谓词能切页，重入时外层计划必须丢弃。"""
        if self._closed or self.menu is None:
            return
        if self._refreshing or self.configuration.applying:
            return
        self._refreshing = True
        try:
            self.mount.validate()
            self.runner.retire()
            changed = self.catalog.sync()
            if changed:
                self.focus.reset()
            states = self._states()
            if states is None or self.catalog.revision != self.registry.revision:
                QTimer.singleShot(0, self, self.refresh)
                return
            target, refusal = states.pop(SAVE, (None, Refusal.UNAVAILABLE))
            self.menu.update_save(target, refusal)
            self.menu.update_operations(states, self.catalog.captions)
            self._install()
            if changed:
                self.catalog_changed.emit()
            else:
                self.availability_changed.emit()
        finally:
            self._refreshing = False

    def _states(self) -> dict[str, tuple[Target, Refusal | None]] | None:
        """只求当前页面的可用性，回调换页或撤销任一条目时丢弃整份旧计划。"""
        page = self.mount.current
        states = {}
        if page is None:
            return states
        for entry in self.registry.entries(page.owner):
            target = Target(page.owner, page.revision, entry.id, entry.serial)
            refusal = self.runner.refusal(target)
            if page is not self.mount.current or refusal == Refusal.STALE_TARGET or self._closed:
                return None
            states[entry.id] = (target, refusal)
        return states

    def _install(self) -> None:
        page = self.mount.current
        available = self.catalog.keymap.scene(page.owner.plugin_id if page else None)
        bindings = {key: available[key] for key, action in self.actions.actions.items()
                    if key in available and action.isEnabled()}
        self.actions.install(bindings)

    @Slot()
    def retranslate(self) -> None:
        """响应语言切换，保留命令与待处理请求。"""
        if self.menu is not None and not self._closed:
            self.chords.cancel()
            self.menu.retranslate()
            self.catalog.sync(language=True)
            self.refresh()
            self.catalog_changed.emit()

    @staticmethod
    def _log_error(target: Target, reason: str) -> None:
        LoggerManager().error(get_name(), f"桌面命令 {target.command_id} 执行异常，类型 {reason}")

    def _feedback(self, target: Target, result: CommandResult) -> None:
        """只反馈已确认的业务终态，不显示原始异常、过期结果或取消提示。"""
        status = result.status
        if status == CommandStatus.CANCELLED or self._closed:
            return
        if status == CommandStatus.FAILED:
            LoggerManager().error(get_name(), f"插件报告桌面命令 {target.command_id} 失败")
        if not self.actions.window.isVisible():
            return
        display = {
            CommandStatus.SUCCESS: (Notification.success, tr("shortcuts", "success")),
            CommandStatus.NO_CHANGES: (Notification.info, tr("shortcuts", "unchanged")),
            CommandStatus.FAILED: (Notification.error, tr("shortcuts", "failed")),
        }
        notify, fallback = display[status]
        message = sanitize_text(result.message) if isinstance(result.message, str) else ""
        title = self.actions.caption(self.actions.actions[target.command_id])
        self._notice = notify(self.actions.window, title, message or fallback)

    @Slot()
    def _stop(self) -> None:
        """即使窗口绕过正常退出直接销毁，也先冻结命令，避免子控件析构时访问菜单。"""
        if self._closed:
            return
        self._closed = True
        self.configuration.closed = True
        self.runner.close()
        self.registry.clear()

    def close(self) -> None:
        """正常退出时主动断开 UI 连接。直接销毁时由 Qt 回收子对象，不再访问它们。"""
        if self._closed:
            return
        self._stop()
        self.focus.close()
        self.mount.clear()
        self.actions.install({})
        for action in self.actions.actions.values():
            action.setEnabled(False)
