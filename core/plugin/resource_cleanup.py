"""插件卸载时隔离各资源的回收失败，避免一个插件阻断整批退出。"""

from collections.abc import Callable

from core.interfaces import IPlugin
from core.observability.sanitize import sanitize_text


class PluginCleanup:
    """每次实例卸载独立收集错误，调用方统一汇报和记录。"""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.cancelled = 0

    def run(self, step: str, action: Callable[[], object]) -> None:
        """执行单个回收动作，将异常脱敏并附上步骤名称后继续清理。"""
        try:
            action()
        except Exception as exc:
            self.errors.append(f"{step}失败: {sanitize_text(exc) or type(exc).__name__}")

    def cancel_tasks(self, plugin: IPlugin) -> None:
        """取消该插件的任务，仅将已处理项计入回执。"""
        manager = getattr(getattr(plugin, "_services", None), "task_manager", None)
        if manager is None:
            return
        result = manager.cancel_tasks_by_plugin(plugin.plugin_id)
        unfinished = result.get("unfinished", 0)
        if unfinished:
            self.errors.append(f"{unfinished} 个任务未确认停止")
        self.cancelled = sum(result.values()) - unfinished

    def release_widget(self, plugin: IPlugin) -> None:
        """仅释放旧插件基类已有的缓存，不要求新插件实现任何附加接口。"""
        widget = getattr(plugin, "_cached_widget", None)
        if widget is None:
            return
        self.run("隐藏插件界面", widget.hide)
        self.run("销毁插件界面", widget.deleteLater)
        plugin._cached_widget = None
        plugin._cached_parent = None
