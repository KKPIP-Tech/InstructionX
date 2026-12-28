"""桌面命令的可选插件契约。无 GUI 的宿主不需要导入 Qt 或构造后端。"""

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget


class CommandStatus(StrEnum):
    """插件确认的业务终态。开始执行或提交任务不代表写入成功。"""

    SUCCESS = "success"
    NO_CHANGES = "no_changes"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class CommandResult:
    """处理器返回的终态和可给用户阅读的说明。禁止包含密钥或原始异常。"""

    status: CommandStatus
    message: str | None = None


@dataclass(frozen=True, slots=True)
class CommandOwner:
    """宿主分配的安装 ID 和加载代次。重载沿用安装 ID，生成新的代次。"""

    plugin_id: str
    generation: int


@dataclass(frozen=True, slots=True)
class CommandContext:
    """单次调用的只读上下文。root 仅限 GUI 线程使用，后台任务请传业务快照。"""

    command_id: str
    request_id: str
    source: str
    owner: CommandOwner
    revision: int
    root: "QWidget"


@dataclass(frozen=True, slots=True)
class PendingCommand:
    """异步回执。completion 只在写入结束后完成，is_current 在 GUI 线程核验文档版本。"""

    request_id: str
    completion: Future[CommandResult]
    is_current: Callable[[], bool] | None = None


type Handler = Callable[[CommandContext], CommandResult | PendingCommand]
type Predicate = Callable[[], bool]


class Registration(Protocol):
    """一项声明的独立注销句柄，重载后旧句柄无法撤销新注册。"""

    def dispose(self) -> None:
        """幂等撤销本次声明，无返回值。"""
        ...


class IPluginCommands(Protocol):
    """仅提供当前插件的命令声明能力，不能查找或执行其他插件的命令。"""

    def provide_save(self, handler: Handler, *, enabled_when: Predicate | None = None) -> Registration:
        """在构造或加载期间声明保存回调和可用条件，重复声明抛出 ValueError。"""
        ...

    def register(self, local_id: str, *, title: str, handler: Handler,
                 title_key: tuple[str, str] | None = None,
                 default_bindings: tuple[str, ...] = (),
                 enabled_when: Predicate | None = None) -> Registration:
        """声明插件本地命令，返回撤销句柄。重复或非法标识与空标题抛出 ValueError。

        local_id 在同一安装内稳定。title 为回退标题，title_key 是插件语言组和键。
        default_bindings 的每项为完整可移植序列。handler 仅在 enabled_when 允许时执行。
        """
        ...

    def invalidate(self) -> None:
        """请求 GUI 线程重新计算当前插件的可用状态，不会执行命令。"""
        ...
