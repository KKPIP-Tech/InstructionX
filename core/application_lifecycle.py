"""应用级生命周期协调器，统一记录关闭顺序、异常和全局截止期。"""

import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, List, Optional

from core.data import DataProvider
from core.llm.llm_provider import LLMProvider
from core.llm.usage_record_store import UsageRecordStore
from core.observability.sanitize import sanitize_text
from core.plugin.manager import PluginManager
from core.task import BackgroundTaskManager


_MCP_MODULE = "core.mcp.manager"
_MILLISECONDS = 1000
_STEP_NAMES = (
    "stop_external_calls",
    "stop_new_tasks",
    "cancel_plugin_tasks",
    "close_mcp",
    "unload_plugins",
    "stop_task_manager",
    "close_llm",
    "flush_usage",
    "close_data_provider",
    "close_ui",
)


@dataclass(frozen=True, slots=True)
class LifecycleStepResult:
    """单个关闭步骤的结构化结果。"""

    name: str
    status: str
    elapsed_ms: float
    error: str = ""


@dataclass(frozen=True, slots=True)
class ShutdownReport:
    """完整关闭报告，success 仅在无失败和超时时为真。"""

    steps: List[LifecycleStepResult]
    timed_out: bool
    success: bool


@dataclass(slots=True)
class LifecycleServices:
    """生命周期依赖容器，测试可注入受控替身。"""

    task_manager: Any = None
    plugin_manager: Any = None
    mcp_manager: Any = None
    llm_provider: Any = None
    usage_store: Any = None
    data_provider: Any = None
    close_ui: Optional[Callable[[], None]] = None

    @classmethod
    def running(cls, close_ui: Callable[[], None] | None = None) -> "LifecycleServices":
        """在退出时快照已启动的服务及可选 UI 清理函数，不为清理而创建服务。"""
        # MCP 是可选子系统。只查询已加载的模块，避免退出时导入 SDK 或创建客户端。
        loaded_mcp = sys.modules.get(_MCP_MODULE)
        return cls(
            task_manager=BackgroundTaskManager._instance,
            plugin_manager=PluginManager._instance,
            mcp_manager=getattr(loaded_mcp, "_module_instance", None),
            llm_provider=LLMProvider._instance,
            usage_store=UsageRecordStore._instance,
            data_provider=DataProvider._instance,
            close_ui=close_ui,
        )


def _result_error(result: object) -> str:
    """将现有任务摘要、逐插件回收报告和 MCP、用量回执归并为脱敏错误。"""
    if isinstance(result, dict):
        count = result.get("unfinished", 0)
        return f"{count} 个任务未确认停止" if count else ""
    if isinstance(result, (list, tuple)):
        return "；".join(filter(None, map(_result_error, result)))
    if result is False or getattr(result, "success", True) is False:
        errors = getattr(result, "errors", ())
        reason = "；".join(map(str, errors)) or getattr(result, "error", "")
        return sanitize_text(reason or "服务未完成清理")
    return ""


class ApplicationLifecycle:
    """按固定顺序关闭应用资源，单步异常不阻断后续清理。"""

    DEFAULT_TIMEOUT = 15.0

    def __init__(self, services: Optional[LifecycleServices] = None):
        self._services = services if services is not None else LifecycleServices.running()
        self._started = False
        self._lock = threading.Lock()

    def shutdown(self, timeout: float = DEFAULT_TIMEOUT) -> ShutdownReport:
        """在全局截止期内执行关闭；重复调用只返回 skipped 报告。"""
        # 关闭 Qt 窗口时可能同步重入。不得在持锁状态下运行插件或用户回调。
        with self._lock:
            if self._started:
                return self._skipped_report()
            self._started = True
        started = time.monotonic()
        deadline = started + timeout
        steps = [
            self._run_step("stop_external_calls", self._stop_external, deadline),
            self._run_step("stop_new_tasks", self._stop_new_tasks, deadline),
            self._run_step("cancel_plugin_tasks", self._cancel_plugin_tasks, deadline),
            self._run_step("close_mcp", self._close_mcp, deadline),
            self._run_step("unload_plugins", self._unload_plugins, deadline, direct=True),
            self._run_step("stop_task_manager", self._stop_task_manager, deadline),
            self._run_step("close_llm", self._close_llm, deadline),
            self._run_step("flush_usage", self._flush_usage, deadline),
            self._run_step("close_data_provider", self._close_data_provider, deadline),
            self._run_step("close_ui", self._close_ui, deadline, direct=True),
        ]
        timed_out = any(step.status == "timeout" for step in steps)
        success = all(step.status in ("success", "skipped") for step in steps)
        return ShutdownReport(steps, timed_out, success)

    def _run_step(self, name: str, resolve: Callable, deadline: float,
                  direct: bool = False) -> LifecycleStepResult:
        """执行一步并隔离异常；UI 步骤在主线程，其他步骤受线程截止期约束。"""
        started = time.monotonic()
        try:
            action = resolve()
        except Exception as exc:
            return LifecycleStepResult(name, "failed", 0.0, sanitize_text(exc))
        if action is None:
            return LifecycleStepResult(name, "skipped", 0.0)
        remaining = max(0.0, deadline - started)
        if remaining == 0 and not direct:
            return LifecycleStepResult(name, "timeout", 0.0, "全局关闭截止期已耗尽")
        error = ""

        def invoke() -> None:
            nonlocal error
            try:
                error = _result_error(action())
            except Exception as exc:
                error = sanitize_text(exc) or type(exc).__name__

        if direct:
            invoke()
        else:
            worker = threading.Thread(target=invoke, daemon=True, name=f"Lifecycle-{name}")
            try:
                worker.start()
                worker.join(timeout=max(0.0, deadline - time.monotonic()))
            except RuntimeError as exc:
                return LifecycleStepResult(name, "failed", 0.0, sanitize_text(exc))
        finished = time.monotonic()
        elapsed = (finished - started) * _MILLISECONDS
        if finished > deadline or (not direct and worker.is_alive()):
            return LifecycleStepResult(name, "timeout", elapsed, error or "步骤超过全局截止期")
        return LifecycleStepResult(name, "failed" if error else "success", elapsed, error)

    def _skipped_report(self) -> ShutdownReport:
        steps = [LifecycleStepResult(name, "skipped", 0.0) for name in _STEP_NAMES]
        return ShutdownReport(steps, False, True)

    def _stop_external(self):
        manager = self._services.mcp_manager
        return manager.stop_server if manager else None

    def _stop_new_tasks(self):
        manager = self._services.task_manager
        return manager.stop_accepting_tasks if manager else None

    def _cancel_plugin_tasks(self):
        manager = self._services.plugin_manager
        return manager.cancel_all_plugin_tasks if manager else None

    def _close_mcp(self):
        manager = self._services.mcp_manager
        return manager.shutdown if manager else None

    def _unload_plugins(self):
        manager = self._services.plugin_manager
        return manager.shutdown_plugins if manager else None

    def _stop_task_manager(self):
        manager = self._services.task_manager
        return manager.shutdown if manager else None

    def _close_llm(self):
        provider = self._services.llm_provider
        return provider.close if provider else None

    def _flush_usage(self):
        store = self._services.usage_store
        if store is None:
            return None
        return getattr(store, "flush_detailed", None) or store.flush

    def _close_data_provider(self):
        provider = self._services.data_provider
        return provider.close if provider else None

    def _close_ui(self):
        return self._services.close_ui
