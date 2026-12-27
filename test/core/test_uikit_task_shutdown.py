"""退出与重载不能删除插件希望下次继续恢复的计划。"""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.application_lifecycle import ApplicationLifecycle, LifecycleServices
from core.plugin.manager import PluginManager
from core.task import BackgroundTaskManager
from core.task.task_model import TaskStatus
from core.task.task_storage import TaskStorage


_PLUGIN = "uikit-exit-probe"
_INTERVAL_SECONDS = 600
_TIMEOUT = 4
_DRAIN_SECONDS = 0.03


@pytest.fixture
def services(tmp_path):
    """仅使用当前测试的持久化目录和真正的工作线程。"""
    storage = TaskStorage(data_dir=str(tmp_path))
    tasks = BackgroundTaskManager()
    plugins = PluginManager()
    plugin = SimpleNamespace(
        plugin_id=_PLUGIN, plugin_name="模拟插件",
        _services=SimpleNamespace(task_manager=tasks),
        on_plugin_unloaded=Mock(), _plugin_dir=None,
    )
    plugins.register_plugin(plugin)
    yield tasks, plugins, plugin, storage
    tasks.shutdown()


def _scheduled():
    """占位计划只在手动触发时执行。"""
    return "done"


def _shutdown(tasks, plugins):
    """调用真实应用关闭顺序。"""
    return ApplicationLifecycle(LifecycleServices(task_manager=tasks, plugin_manager=plugins)).shutdown()


@pytest.mark.parametrize("closing", [False, True])
def test_preserve_schedule_for_restore(services, closing, tmp_path):
    """重载或退出后，旧实例停止调度，新实例可从存储恢复原计划。"""
    tasks, plugins, _, storage = services
    task_id = tasks.register_scheduled_task(_PLUGIN, "计划", _scheduled, _INTERVAL_SECONDS)
    assert task_id in tasks._running_scheduled_tasks
    if closing:
        assert _shutdown(tasks, plugins).success
    else:
        plugins.shutdown_plugins()
    assert task_id not in tasks._running_scheduled_tasks
    assert storage.get_scheduled_task(task_id) is not None
    if closing:
        TaskStorage._instance = None
        TaskStorage(data_dir=str(tmp_path))
        tasks = BackgroundTaskManager()
    try:
        tasks.register_scheduled_task_factory(_PLUGIN, _scheduled)
        assert tasks._running_scheduled_tasks[task_id].func is _scheduled
        assert tasks.unregister_scheduled_task(task_id)
        assert tasks._storage.get_scheduled_task(task_id) is None
    finally:
        tasks.shutdown()


def test_cooperative_task_finishes_before_unload(services):
    """受控取消后的清理晚于取消请求，宿主必须等到任务结束才报告成功。"""
    tasks, plugins, plugin, _ = services
    running, finished = threading.Event(), threading.Event()
    observed = []
    plugin.on_plugin_unloaded.side_effect = lambda: observed.append(finished.is_set())

    def run(token):
        running.set()
        try:
            assert token._event.wait(_TIMEOUT)
            threading.Event().wait(0.06)
            token.raise_if_cancelled()
        finally:
            finished.set()

    tasks.register_cancellable_task(_PLUGIN, "临时任务", run)
    assert running.wait(_TIMEOUT)
    report = _shutdown(tasks, plugins)
    assert observed == [True]
    assert report.success


def test_non_cooperative_worker_cannot_report_success(services, monkeypatch):
    """不响应取消的任务到期须如实计入未确认，不得伪造取消成功。"""
    tasks, plugins, _, _ = services
    running, release = threading.Event(), threading.Event()

    def run(token):
        running.set()
        release.wait(_TIMEOUT)
        token.raise_if_cancelled()

    tasks.register_cancellable_task(_PLUGIN, "不配合", run)
    assert running.wait(_TIMEOUT)
    monkeypatch.setattr(tasks, "LONG_TASK_STOP_TIMEOUT", _DRAIN_SECONDS)
    tasks.stop_accepting_tasks()
    try:
        result = plugins.cancel_all_plugin_tasks()
        assert result["unfinished"] == 1 and not result["cancelled"]
    finally:
        release.set()


def test_long_job_stopped_once_before_callback(services):
    """长期任务只收到一次停止请求，完成后才调用插件卸载钩子。"""
    tasks, plugins, plugin, storage = services
    running, release, done = threading.Event(), threading.Event(), threading.Event()
    stop = Mock(side_effect=release.set)
    observed = []
    plugin.on_plugin_unloaded.side_effect = lambda: observed.append(done.is_set())

    def run():
        running.set()
        release.wait(_TIMEOUT)
        done.set()

    task_id = tasks.register_long_running_task(_PLUGIN, "长期任务", run, stop_callback=stop)
    assert running.wait(_TIMEOUT)
    report = _shutdown(tasks, plugins)
    assert report.success and observed == [True]
    stop.assert_called_once()
    assert storage.get_long_running_task(task_id).current_status == "stopped"


def test_foreign_cancel_failure_does_not_block_real_manager(services):
    """一个外部任务服务失败，不能阻止其他插件结束，异常详情须脱敏。"""
    tasks, plugins, _, _ = services
    extra = Mock()
    extra.cancel_tasks_by_plugin.side_effect = RuntimeError("token=private_value")
    plugins.register_plugin(SimpleNamespace(
        plugin_id="failing", plugin_name="failing", _services=SimpleNamespace(task_manager=extra),
        _plugin_dir=None, on_plugin_unloaded=Mock(),
    ))
    running, finished = threading.Event(), threading.Event()

    def run(token):
        running.set()
        if token._event.wait(_TIMEOUT):
            finished.set()
        token.raise_if_cancelled()

    tasks.register_cancellable_task(_PLUGIN, "配合", run)
    assert running.wait(_TIMEOUT)
    report = _shutdown(tasks, plugins)
    assert not report.success and "private_value" not in repr(report)
    assert finished.is_set()


def test_storage_error_still_signals_cooperative_and_long_jobs(services, monkeypatch):
    """一次取消写盘失败应如实报错，并继续请求当前任务及长期任务结束。"""
    tasks, plugins, _, storage = services
    running, long_running = threading.Event(), threading.Event()
    stopped, long_stop = threading.Event(), threading.Event()
    original = storage.save_task

    def reject_cancelling(task):
        if task.status is TaskStatus.CANCELLING:
            raise OSError("token=private_value")
        original(task)

    def run(token):
        running.set()
        if token._event.wait(_TIMEOUT):
            stopped.set()
        token.raise_if_cancelled()

    def run_long():
        long_running.set()
        long_stop.wait(_TIMEOUT)

    tasks.register_cancellable_task(_PLUGIN, "受影响的任务", run)
    tasks.register_long_running_task(_PLUGIN, "长期任务", run_long, stop_callback=long_stop.set)
    assert running.wait(_TIMEOUT) and long_running.wait(_TIMEOUT)
    monkeypatch.setattr(storage, "save_task", reject_cancelling)
    report = _shutdown(tasks, plugins)
    assert not report.success and "private_value" not in repr(report)
    assert long_stop.is_set() and stopped.is_set()


def test_stop_callback_error_reaches_shutdown_report(services):
    """长期任务即使及时结束，失败的停止回调也不能被记录为成功。"""
    tasks, plugins, _, _ = services
    running, release = threading.Event(), threading.Event()

    def run():
        running.set()
        release.wait(_TIMEOUT)

    def stop():
        release.set()
        raise OSError("token=private_value")

    tasks.register_long_running_task(_PLUGIN, "长期任务", run, stop_callback=stop)
    assert running.wait(_TIMEOUT)
    report = _shutdown(tasks, plugins)
    assert not report.success
    assert "private_value" not in repr(report)
    assert "停止回调" in repr(report)
