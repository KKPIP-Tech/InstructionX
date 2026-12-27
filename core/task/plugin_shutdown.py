"""插件卸载只解除当前代的任务绑定，保留下次加载需要的定时计划。"""

import time
from concurrent.futures import Future, wait

from core.observability.sanitize import sanitize_text
from core.task.background_task import BackgroundTaskManager
from core.task.task_model import BackgroundTask, LongRunningTask, TaskStatus


class PluginTaskDrain:
    """在任务锁内截取本代任务，在锁外发出取消并共用一个等待截止期。"""

    def __init__(self, manager: BackgroundTaskManager, plugin_ids: set[str]) -> None:
        self._manager = manager
        self._plugins = plugin_ids
        self._short: list[BackgroundTask] = []
        self._long: list[LongRunningTask] = []
        self._scheduled: list[Future] = []
        self._futures: set[Future] = set()
        self._schedule_count = 0

    def _detach(self) -> None:
        """先解除调度和工厂绑定，防止旧回调在卸载后再次触发。"""
        manager = self._manager
        with manager._task_lock:
            for plugin_id in self._plugins:
                manager._scheduled_task_factories.pop(plugin_id, None)
                manager._long_running_task_factories.pop(plugin_id, None)
            self._detach_schedules()
            self._short = [task for task in manager._running_tasks.values()
                           if task.plugin_id in self._plugins]
            self._long = [task for task in manager._running_long_running_tasks.values()
                          if task.plugin_id in self._plugins]
            for task in self._long:
                manager._running_long_running_tasks.pop(task.task_id, None)
                timer = manager._restart_timers.pop(task.task_id, None)
                if timer is not None:
                    timer.cancel()
            self._futures.update(manager._futures[task.task_id] for task in self._short + self._long
                                 if task.task_id in manager._futures)

    def _detach_schedules(self) -> None:
        """移除内存计划；持久化删除只由用户显式注销操作执行。"""
        manager = self._manager
        for task_id, task in list(manager._running_scheduled_tasks.items()):
            if task.plugin_id not in self._plugins:
                continue
            manager._running_scheduled_tasks.pop(task_id)
            manager._scheduled_pending.discard(task_id)
            manager._warned_no_func_tasks.discard(task_id)
            self._schedule_count += 1
            future = manager._scheduled_futures.get(task_id)
            if future is not None:
                self._scheduled.append(future)
                self._futures.add(future)

    def _request_stops(self, deadline: float) -> list[str]:
        """单个任务取消失败不能阻止同批其余任务收到停止请求。"""
        errors = []
        for future in self._scheduled:
            future.cancel()
        for task in self._short:
            try:
                self._manager.request_task_cancellation(task.task_id)
            except Exception as exc:
                errors.append(f"任务取消失败 {task.task_id}: {sanitize_text(exc)}")
        errors.extend(self._manager._stop_long_tasks(self._long, deadline))
        with self._manager._task_lock:
            for task in self._long:
                self._manager._futures.pop(task.task_id, None)
        return errors

    def stop(self, timeout: float = 0.0) -> dict[str, int]:
        """按秒限时等待，返回各类数量。取消出错时完成其余清理后抛出 RuntimeError。"""
        deadline = time.monotonic() + timeout
        self._detach()
        errors = self._request_stops(deadline)
        # Future 完成包括执行回调。取消令牌置位只表示收到请求，不能视为已退出。
        pending = [future for future in self._futures if not future.done()]
        if pending and timeout > 0:
            wait(pending, timeout=max(0.0, deadline - time.monotonic()))
        unfinished = sum(not future.done() for future in pending)
        if errors:
            if unfinished:
                errors.append(f"{unfinished} 个任务未确认停止")
            raise RuntimeError("；".join(errors))
        return {
            "cancelled": sum(task.status is TaskStatus.CANCELLED for task in self._short),
            "scheduled": self._schedule_count,
            "long": len(self._long),
            "unfinished": unfinished,
        }
