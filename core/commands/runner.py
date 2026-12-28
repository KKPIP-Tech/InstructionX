"""桌面命令只在 GUI 线程派发。后台完成回调只负责转交，不读取控件。"""

from collections.abc import Callable
from concurrent.futures import CancelledError, Future
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from uuid import uuid4

from core.commands.registry import CommandRegistry, Entry
from core.interfaces.i_commands import (
    CommandContext, CommandOwner, CommandResult, CommandStatus, PendingCommand, Predicate,
)


class Refusal(StrEnum):
    """宿主拒绝执行的原因，与插件业务结果分离。"""

    UNAVAILABLE = "unavailable"
    BUSY = "busy"
    STALE_TARGET = "stale_target"


@dataclass(frozen=True, slots=True)
class Target:
    """由 QAction 捕获的不可变目标，不持有控件、处理器或插件实例。"""

    owner: CommandOwner
    revision: int
    command_id: str
    serial: int

    @property
    def slot(self) -> tuple[str, str]:
        """返回跨重载的互斥范围。同一安装的同一操作必须等待上一次写入结束。"""
        return self.owner.plugin_id, self.command_id


@dataclass(frozen=True, slots=True)
class Callbacks:
    """宿主负责验证挂载、GUI 线程投递、刷新状态及显示结果。"""

    root: Callable[[Target], object | None]
    refresh: Callable[[], None]
    post: Callable[[Target, str, Future[CommandResult]], None]
    feedback: Callable[[Target, CommandResult], None]
    error: Callable[[Target, str], None]


class CommandRunner:
    """一个窗口的请求互斥和终态核验。即使卸载了旧实例，未完成的写入仍然互斥。"""

    def __init__(self, registry: CommandRegistry, callbacks: Callbacks) -> None:
        self._registry = registry
        self._ui = callbacks
        self._busy: dict[tuple[str, str], str] = {}
        self._guards: dict[str, tuple[Target, Predicate]] = {}
        self._checking: set[Target] = set()
        self._invalid: set[str] = set()
        self._closed = False

    def _entry(self, target: Target) -> Entry | None:
        if self._closed or self._ui.root(target) is None:
            return None
        return next((item for item in self._registry.entries(target.owner)
                     if item.id == target.command_id and item.serial == target.serial), None)

    def refusal(self, target: Target) -> Refusal | None:
        """核验当前命令。返回 None 表示可执行，谓词内切页或注销视为过期。"""
        entry = self._entry(target)
        if entry is None:
            return Refusal.STALE_TARGET
        if target.slot in self._busy or target in self._checking:
            return Refusal.BUSY
        if entry.enabled_when is None:
            return None
        self._checking.add(target)
        try:
            enabled = entry.enabled_when()
            if not isinstance(enabled, bool):
                raise TypeError("命令可用条件必须返回 bool")
        except Exception as error:
            self._ui.error(target, type(error).__name__)
            return Refusal.UNAVAILABLE
        finally:
            self._checking.discard(target)
        if self._entry(target) is not entry:
            return Refusal.STALE_TARGET
        return None if enabled else Refusal.UNAVAILABLE

    def dispatch(self, target: Target, source: str) -> CommandResult | PendingCommand | Refusal:
        """仅向当前目标发送一次请求。来源是动作或连续键，不能用它跳过有效性检查。"""
        refusal = self.refusal(target)
        if refusal:
            return refusal
        entry = self._entry(target)
        if entry is None:
            return Refusal.STALE_TARGET
        request = uuid4().hex
        self._busy[target.slot] = request
        context = CommandContext(target.command_id, request, source, target.owner, target.revision,
                                 self._ui.root(target))
        try:
            value = entry.handler(context)
        except Exception as error:
            value = self._failed(target, error)
        if isinstance(value, PendingCommand):
            return self._watch(target, request, value)
        return self._finish(target, request, value)

    def _watch(self, target: Target, request: str, pending: PendingCommand) -> PendingCommand | CommandResult:
        """已完成的 Future 同样排入 GUI 队列，避免回调重入。错误请求号仍须等待写入停止。"""
        future = pending.completion
        if not isinstance(future, Future):
            return self._finish(target, request, self._failed(target, TypeError()))
        if pending.request_id != request:
            self._invalid.add(request)
            self._ui.error(target, "请求标识不匹配")
        elif pending.is_current is not None and self._entry(target) is not None:
            self._guards[request] = (target, pending.is_current)
        future.add_done_callback(partial(self._ui.post, target, request))
        self._ui.refresh()
        return pending

    def complete(self, target: Target, request: str, future: Future[CommandResult]) -> None:
        """在 GUI 线程接收已完成的 future。未完成、过期或重复回执绝不释放其他请求。"""
        if self._closed or self._busy.get(target.slot) != request or not future.done():
            return
        try:
            value = future.result()
        except CancelledError:
            value = CommandResult(CommandStatus.CANCELLED)
        except Exception as error:
            value = self._failed(target, error)
        if request in self._invalid:
            self._invalid.remove(request)
            value = CommandResult(CommandStatus.FAILED)
        self._finish(target, request, value)

    def _finish(self, target: Target, request: str, value: object) -> CommandResult:
        """先释放匹配的锁，再检查代次、挂载和文档版本。错误返回值不能产生成功通知。"""
        guard = self._guards.pop(request, None)
        if not isinstance(value, CommandResult) or not isinstance(value.status, CommandStatus):
            value = self._failed(target, TypeError())
        if self._busy.get(target.slot) != request:
            return value
        del self._busy[target.slot]
        self._ui.refresh()
        if self._entry(target) is None:
            return value
        if guard is not None and not self._current_document(target, guard[1]):
            return value
        if self._entry(target) is not None:
            self._ui.feedback(target, value)
        return value

    def _current_document(self, target: Target, guard: Predicate) -> bool:
        try:
            return guard() is True
        except Exception as error:
            self._ui.error(target, type(error).__name__)
            return False

    def _failed(self, target: Target, error: Exception) -> CommandResult:
        self._ui.error(target, type(error).__name__)
        return CommandResult(CommandStatus.FAILED)

    def retire(self) -> None:
        """切页或注销时立即释放文档谓词。只保留未完成请求的值类型标识。"""
        self._guards = {key: item for key, item in self._guards.items() if self._entry(item[0]) is not None}

    def close(self) -> None:
        """窗口退出时停止派发和反馈，不主动取消或重试插件的后台写入。"""
        self._closed = True
        self._guards.clear()
        self._busy.clear()
        self._invalid.clear()
