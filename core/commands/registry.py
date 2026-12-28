"""按插件安装 ID 和加载代次隔离桌面命令，声明成功前不向窗口发布。"""

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import count
from threading import RLock
from weakref import ref

from core.commands.builtins import SAVE
from core.interfaces.i_commands import CommandOwner, Handler, Predicate, Registration
from core.interfaces.i_plugin import IPlugin


_LOCAL_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


@dataclass(frozen=True, slots=True)
class Entry:
    """宿主内部的不可变注册项，序号隔离同一代次中先撤销再声明的回调。"""

    id: str
    serial: int
    handler: Handler
    enabled_when: Predicate | None
    title: str = ""
    title_key: tuple[str, str] | None = None
    defaults: tuple[str, ...] = ()


class _Handle:
    """只弱引用加载事务，长期保留句柄也不会延长旧插件的生命周期。"""

    def __init__(self, batch: "Batch", entry: Entry) -> None:
        self._batch = ref(batch)
        self._id = entry.id
        self._serial = entry.serial

    def dispose(self) -> None:
        """撤销原注册项。代次已退出或条目已替换时不做任何操作。"""
        batch = self._batch()
        if batch is not None:
            batch.remove(self._id, self._serial)


class PluginCommands:
    """插件仅获得本次加载的声明门面，无法指定其他插件的安装 ID。"""

    def __init__(self, batch: "Batch") -> None:
        self._batch = ref(batch)

    def _current(self) -> "Batch":
        batch = self._batch()
        if batch is None:
            raise RuntimeError("插件命令服务已失效")
        return batch

    def provide_save(self, handler: Handler, *, enabled_when: Predicate | None = None) -> Registration:
        """声明保存处理器与可选谓词，重复抛 ValueError，加载结束后抛 RuntimeError。"""
        return self._current().add(SAVE, handler, enabled_when)

    def register(self, local_id: str, *, title: str, handler: Handler,
                 title_key: tuple[str, str] | None = None,
                 default_bindings: tuple[str, ...] = (),
                 enabled_when: Predicate | None = None) -> Registration:
        """声明本地操作，完整 ID 由宿主分配。键位非法时仍保留菜单入口。"""
        if not isinstance(local_id, str) or not _LOCAL_ID.fullmatch(local_id):
            raise ValueError("本地命令 ID 必须是独立的标识符")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("命令需要非空标题")
        if title_key is not None and not self._is_title_key(title_key):
            raise ValueError("翻译标识需要非空的语言组和键名")
        if not isinstance(default_bindings, (tuple, list)) or not all(isinstance(key, str) for key in default_bindings):
            raise TypeError("默认按键应为完整按键序列组成的列表或元组")
        batch = self._current()
        command_id = f"plugin/{batch.owner.plugin_id}/{local_id}"
        return batch.add(command_id, handler, enabled_when, title.strip(), title_key, tuple(default_bindings))

    @staticmethod
    def _is_title_key(key: tuple[str, str]) -> bool:
        return isinstance(key, tuple) and len(key) == 2 and all(isinstance(p, str) and p.strip() for p in key)

    def invalidate(self) -> None:
        """请求刷新当前代次的可用状态，晚到的旧实例通知自动忽略。"""
        batch = self._batch()
        if batch is not None:
            batch.refresh()


class Batch:
    """一个插件的一次加载，包括暂存、整体发布与永久冻结三个状态。"""

    def __init__(self, registry: "CommandRegistry", owner: CommandOwner) -> None:
        self.owner = owner
        self.commands = PluginCommands(self)
        self.instance: IPlugin | None = None
        self._registry = registry
        self._entries: dict[str, Entry] = {}
        self._serial = count(1)
        self._closed = False

    def add(self, command_id: str, handler: Handler, predicate: Predicate | None,
            title: str = "", title_key: tuple[str, str] | None = None,
            defaults: tuple[str, ...] = ()) -> Registration:
        """仅暂存期可追加可调用的处理器，返回按序号撤销的句柄。"""
        with self._registry.lock:
            if self._closed or self.instance is not None:
                raise RuntimeError("仅能在插件加载期间声明命令")
            if command_id in self._entries:
                raise ValueError("重复声明插件命令")
            if not callable(handler) or predicate is not None and not callable(predicate):
                raise TypeError("命令处理器和可用条件必须可调用")
            entry = Entry(command_id, next(self._serial), handler, predicate, title, title_key, defaults)
            self._entries[command_id] = entry
            return _Handle(self, entry)

    def remove(self, command_id: str, serial: int) -> None:
        """仅移除与句柄序号相同的声明，避免旧句柄撤销后来注册的同名操作。"""
        with self._registry.lock:
            entry = self._entries.get(command_id)
            if entry is None or entry.serial != serial:
                return
            del self._entries[command_id]
            if self.instance is not None:
                self._registry.revision += 1
        self.refresh()

    def refresh(self) -> None:
        """仅通知已发布实例。外部 UI 更新不持有注册表锁。"""
        if self.instance is not None:
            self._registry.changed()

    def publish(self, instance: IPlugin) -> None:
        """将成功加载的实例与这一代声明绑定，已提前撤销的加载不会复活。"""
        with self._registry.lock:
            if self._closed or self.instance is not None:
                return
            self.instance = instance
            self._registry.activate(self)
        self.refresh()

    def entries(self) -> tuple[Entry, ...]:
        """在注册表锁内复制当前未撤销的项，供按代次检索。"""
        return tuple(self._entries.values())

    def close(self) -> None:
        """冻结并释放实例和回调，旧句柄不再有权修改命令表。"""
        self._closed = True
        self.instance = None
        self._entries.clear()


class CommandRegistry:
    """桌面宿主的命令注册表。实例先完成生命周期，再整体取代同 UUID 的旧代次。"""

    def __init__(self, changed: Callable[[], None]) -> None:
        self.changed = changed
        self.revision = 0
        self.lock = RLock()
        self._generation = count(1)
        self._loading: set[Batch] = set()
        self._active: dict[str, Batch] = {}

    @contextmanager
    def loading(self, plugin_id: str) -> Iterator[Batch]:
        """为安装 ID 分配代次。未发布或异常退出均销毁自己的暂存项。"""
        with self.lock:
            batch = Batch(self, CommandOwner(plugin_id, next(self._generation)))
            self._loading.add(batch)
        try:
            yield batch
        finally:
            with self.lock:
                self._loading.discard(batch)
                if batch.instance is None:
                    batch.close()

    def activate(self, batch: Batch) -> None:
        """在发布锁内替换同一安装的旧代次，迟到的外层加载不得覆盖新代次。"""
        key = batch.owner.plugin_id
        previous = self._active.get(key)
        if previous and previous.owner.generation > batch.owner.generation:
            batch.close()
            return
        if previous is not None:
            previous.close()
        self._active[key] = batch
        self.revision += 1

    def published(self) -> tuple[tuple[CommandOwner, IPlugin, tuple[Entry, ...]], ...]:
        """在锁内取得各代次的当前声明。调用方只提取展示值，不长期保留回调和实例。"""
        with self.lock:
            return tuple((batch.owner, batch.instance, batch.entries())
                         for batch in self._active.values() if batch.instance is not None)

    def active(self, owner: CommandOwner) -> bool:
        """核实该代次仍处于已发布状态，无命令的只读插件也有独立代次。"""
        with self.lock:
            batch = self._active.get(owner.plugin_id)
            return batch is not None and batch.owner == owner

    def owner_for(self, instance: IPlugin) -> CommandOwner | None:
        """按 Python 对象身份寻找仍在使用的代次，不依赖插件名称和重载后的同名对象。"""
        with self.lock:
            return next((b.owner for b in self._active.values() if b.instance is instance), None)

    def entries(self, owner: CommandOwner) -> tuple[Entry, ...]:
        """只返回匹配安装 ID 和代次的命令快照。"""
        with self.lock:
            batch = self._active.get(owner.plugin_id)
            return batch.entries() if batch and batch.owner == owner else ()

    def revoke(self, plugin_id: str, instance: IPlugin) -> None:
        """按 ID 与实例身份同步冻结，在任何外部资源回收回调开始前完成。"""
        with self.lock:
            batch = self._active.get(plugin_id)
            if not batch or batch.instance is not instance:
                return
            del self._active[plugin_id]
            self.revision += 1
            batch.close()
        self.changed()

    def clear(self) -> None:
        """批量卸载前一次冻结所有实例，避免卸载回调重入其他尚未清理的插件。"""
        with self.lock:
            if not self._loading and not self._active:
                return
            for batch in (*self._loading, *self._active.values()):
                batch.close()
            self._loading.clear()
            self._active.clear()
            self.revision += 1
        self.changed()
