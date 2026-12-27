"""模拟旧插件的清理错误与同 ID 再注册，不执行真实插件。"""

from types import SimpleNamespace
from unittest.mock import Mock

from core.plugin.manager import PluginManager


def _register(manager, name):
    """注入最小插件、任务管理器和卸载回调。"""
    tasks = Mock()
    tasks.cancel_tasks_by_plugin.return_value = {"cancelled": 1, "unfinished": 0}
    plugin = SimpleNamespace(
        plugin_id=name, plugin_name=name, _plugin_dir=None, _cached_widget=None,
        on_plugin_unloaded=Mock(), _services=SimpleNamespace(task_manager=tasks),
    )
    manager.register_plugin(plugin)
    return plugin


def test_release_continues_after_cancel_or_callback_error(mocker):
    """一项清理失败也应调用其余清理动作和后续插件，汇总结果须如实。"""
    manager = PluginManager()
    broken, healthy = _register(manager, "A"), _register(manager, "B")
    broken._services.task_manager.cancel_tasks_by_plugin.side_effect = OSError("cancel")
    broken.on_plugin_unloaded.side_effect = ValueError("token=fake_token")
    widget = Mock()
    broken._cached_widget = widget
    data = mocker.patch("core.plugin.manager.DataProvider")
    reports = manager.shutdown_plugins()
    assert [report.success for report in reports] == [False, True]
    assert len(reports[0].errors) == 2 and "fake_token" not in str(reports)
    assert data.return_value._remove_subscriptions_for_plugin.call_count == 2
    widget.deleteLater.assert_called_once()
    healthy.on_plugin_unloaded.assert_called_once()
    assert not manager.get_all_plugins()


def test_reload_cleans_old_generation_once_and_accepts_new(mocker):
    """相同编号的下一代插件仍可回收，旧实例不得重复收到卸载通知。"""
    manager = PluginManager()
    mocker.patch.object(manager, "load_plugins")
    data = mocker.patch("core.plugin.manager.DataProvider")
    previous = _register(manager, "same")
    manager.release_plugin_resources("same")
    manager.reload_plugins()
    current = _register(manager, "same")
    manager.reload_plugins()
    for plugin in (previous, current):
        plugin.on_plugin_unloaded.assert_called_once()
        plugin._services.task_manager.cancel_tasks_by_plugin.assert_called_once_with("same")
    assert data.return_value._remove_subscriptions_for_plugin.call_count == 2
