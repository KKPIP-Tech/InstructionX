"""插件卸载时隔离各资源的回收失败，避免一个插件阻断整批退出。"""

from collections.abc import Callable, Iterable

from core.interfaces import IPlugin
from core.observability.sanitize import sanitize_text
from core.task import BackgroundTaskManager
from core.task.plugin_shutdown import PluginTaskDrain


def cancel_registered_tasks(plugins: Iterable[IPlugin]) -> dict[str, int]:
    """先统一停止框架任务，再分别取消其他服务的任务；全部尝试后报告局部错误。"""
    summary = {"cancelled": 0, "scheduled": 0, "long": 0, "unfinished": 0}
    shared = BackgroundTaskManager._instance
    draining = set()
    others = []
    for plugin in plugins:
        manager = getattr(getattr(plugin, "_services", None), "task_manager", None)
        if manager is None:
            continue
        if manager is shared and shared._is_shutdown:
            draining.add(plugin.plugin_id)
        else:
            others.append((manager, plugin.plugin_id))

    errors = []
    if draining:
        try:
            summary = PluginTaskDrain(shared, draining).stop(shared.LONG_TASK_STOP_TIMEOUT)
        except Exception as exc:
            errors.append(f"框架任务停止失败: {sanitize_text(exc)}")
    for manager, plugin_id in others:
        try:
            result = manager.cancel_tasks_by_plugin(plugin_id)
            for key in summary:
                summary[key] += result.get(key, 0)
        except Exception as exc:
            errors.append(f"插件 {plugin_id} 任务取消失败: {sanitize_text(exc)}")
    if errors:
        raise RuntimeError("；".join(errors))
    return summary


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
        if manager is BackgroundTaskManager._instance:
            # 退出时已由生命周期线程统一等待，GUI 卸载不可再请求一次或再等一轮。
            if manager._is_shutdown:
                return
            result = PluginTaskDrain(manager, {plugin.plugin_id}).stop()
        else:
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
