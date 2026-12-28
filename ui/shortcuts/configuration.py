"""协调快捷键草稿、配置持久化和窗口按键的发布顺序。"""

from collections.abc import Callable
from functools import partial

from core.commands.bindings import Bindings
from core.commands.editor import BindingDraft, EditError
from core.commands.policy import Problem
from core.commands.preferences import Document, Issue, SettingsError, ShortcutStore
from core.commands.registry import CommandRegistry
from ui.shortcuts.actions import WindowActions
from ui.shortcuts.catalog import Catalog
from ui.shortcuts.codec import portable
from utils.logging_tools import LoggerManager, get_name


class ShortcutConfiguration:
    """每个窗口一份已确认快照。安装期间阻止重入，磁盘和 Qt 安装都成功才换代。"""

    def __init__(self, actions: WindowActions, catalog: Catalog, registry: CommandRegistry) -> None:
        self._actions = actions
        self._catalog = catalog
        self._registry = registry
        self._store: ShortcutStore | None = None
        self.document = Document()
        self.applying = False
        self.closed = False

    def load(self, store: ShortcutStore) -> None:
        """在加载插件前读入应用配置。未知命令保留到对应插件发布声明。"""
        self._store = store
        self.document = store.load()
        self._catalog.configure(self.document.values)

    def draft(self) -> BindingDraft:
        """返回隔离的设置副本，不安装其中尚未应用的按键。"""
        catalog = self._catalog
        return BindingDraft(self.document, catalog.commands, catalog.check, catalog.revision)

    def _require_current(self, draft: BindingDraft) -> None:
        """拒绝已替换的插件声明或旧草稿，即使重载后的 UUID 和标题没有变化。"""
        if self.closed or draft.base is not self.document or draft.commands != self._catalog.commands:
            raise EditError(Problem.STALE)
        if draft.catalog_revision != self._registry.revision or self._catalog.revision != self._registry.revision:
            raise EditError(Problem.STALE)

    def apply(self, draft: BindingDraft, install: Callable[[], None]) -> None:
        """单次发布草稿。校验失败抛出 EditError，写入或安装失败抛出 SettingsError。"""
        if self.applying:
            raise EditError(Problem.STALE)
        self._require_current(draft)
        if self._store is None or self.document.issue:
            raise SettingsError(self.document.issue or Issue.READ)
        if not draft.dirty:
            return
        data = draft.encode(portable)
        self.applying = True
        try:
            publish = partial(self._publish, draft, install)
            self.document = self._store.commit(self.document, data, publish)
        finally:
            self.applying = False

    def _publish(self, draft: BindingDraft, install: Callable[[], None], document: Document) -> None:
        """再次检查持久化和 Qt 信号间隙。发生部分安装时按旧键表还原真实 QAction。"""
        self._require_current(draft)
        old_values = self._catalog.overrides
        old_bindings = self._actions.installed.copy()
        try:
            self._catalog.configure(document.values)
            install()
            self._require_current(draft)
        except Exception:
            self._catalog.configure(old_values)
            self._restore(old_bindings)
            raise

    def _restore(self, old_bindings: dict[str, Bindings]) -> None:
        if self.closed:
            return
        try:
            self._actions.restore(old_bindings)
        except Exception as error:
            LoggerManager().error(get_name(), f"恢复窗口快捷键失败，类型 {type(error).__name__}")
            raise
