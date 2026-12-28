"""插件管理器与可选桌面命令后端之间的加载边界。"""

from contextlib import AbstractContextManager
from typing import Protocol

from .i_commands import IPluginCommands
from .i_plugin import IPlugin


class CommandBatch(Protocol):
    """插件成功加载前只收集声明。未发布便离开上下文时撤销整批。"""

    commands: IPluginCommands

    def publish(self, instance: IPlugin) -> None:
        """发布刚完成加载的实例 instance 的全部声明。"""
        ...


class ICommandBackend(Protocol):
    """仅宿主使用的生命周期接口，脚本、旧加载路径及进程外宿主允许缺省。"""

    def loading(self, plugin_id: str) -> AbstractContextManager[CommandBatch]:
        """为安装 ID 创建一次独立加载事务，失败退出时仅回滚本次事务。"""
        ...

    def revoke(self, plugin_id: str, instance: IPlugin) -> None:
        """仅撤销安装 ID 和对象身份同时匹配的实例，不重复调用生命周期钩子。"""
        ...

    def clear(self) -> None:
        """在批量卸载或退出前同步冻结所有声明，包含尚未发布的加载。"""
        ...
