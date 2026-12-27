"""验证桌面退出装配、插件卸载线程与真实清理结果。"""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from core.application_lifecycle import ApplicationLifecycle, LifecycleServices
from core.data import DataProvider
from core.llm.usage_record_store import UsageRecordStore
from core.mcp.manager import MCPShutdownReport
from core.plugin.manager import PluginManager, ResourceReleaseReport


def test_empty_shutdown_has_no_side_effects():
    """无服务时不初始化用量存储，所有缺省步骤均真实跳过。"""
    assert UsageRecordStore._instance is None
    report = ApplicationLifecycle().shutdown()
    assert report.success and all(step.status == "skipped" for step in report.steps)
    assert UsageRecordStore._instance is None


def test_structured_failures_survive_until_ui_cleanup():
    """未完成任务和结构化失败不得被当作正常返回，最后仍然回收 UI。"""
    close = Mock(return_value=None)
    services = LifecycleServices(
        plugin_manager=SimpleNamespace(
            cancel_all_plugin_tasks=lambda: {"unfinished": 2},
            shutdown_plugins=lambda: [ResourceReleaseReport("example", False)],
        ),
        mcp_manager=SimpleNamespace(
            stop_server=lambda: None,
            shutdown=lambda: MCPShutdownReport(False, ("token=private_value",)),
        ),
        usage_store=SimpleNamespace(
            flush_detailed=lambda: SimpleNamespace(success=False, pending=1, error="冲刷未完成"),
        ),
        close_ui=close,
    )
    report = ApplicationLifecycle(services).shutdown()
    close.assert_called_once()
    assert not report.success
    assert "private_value" not in repr(report)
    assert {step.name for step in report.steps if step.status == "failed"} == {
        "cancel_plugin_tasks", "close_mcp", "unload_plugins", "flush_usage"
    }


def test_snapshot_and_nested_quit_release_once(qapp, monkeypatch):
    """退出回调嵌套时每个服务只运行一次，插件与控件始终在 GUI 线程释放。"""
    root = QWidget()
    calls = []
    def unload():
        calls.append(("unload", threading.get_ident()))
        root.deleteLater()
        assert all(step.status == "skipped" for step in lifecycle.shutdown().steps)

    def close_ui():
        calls.append(("ui", threading.get_ident()))
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    services = SimpleNamespace(cancel_all_plugin_tasks=lambda: {}, shutdown_plugins=unload)
    monkeypatch.setattr(PluginManager, "_instance", services)
    provider = SimpleNamespace(close=Mock(return_value=None))
    monkeypatch.setattr(DataProvider, "_instance", provider)
    lifecycle = ApplicationLifecycle(LifecycleServices.running(close_ui))
    report = lifecycle.shutdown()
    assert report.success and not isValid(root)
    assert calls == [("unload", threading.get_ident()), ("ui", threading.get_ident())]
    provider.close.assert_called_once()
