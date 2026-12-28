"""用真实 PluginManager 初始化和撤销命令，外部服务均为本地替身。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.commands.registry import CommandRegistry
from core.interfaces import PluginServices
from core.plugin.manager import PluginManager


class SavePlugin:
    """在进入加载回调前声明保存的示例插件。"""

    plugin_name = "示例"
    active_at_unload = None

    def __init__(self, services):
        self.commands = services.commands
        self.save = Mock()
        self.handle = self.commands.provide_save(self.save) if self.commands else None

    @property
    def plugin_id(self):
        """返回宿主分配的安装 ID。"""
        return self._plugin_id

    def on_plugin_loaded(self):
        """钩子仅在目录加载时运行。"""
        self.loaded = True

    def on_plugin_unloaded(self):
        """卸载钩子尝试重新检查自己的命令。"""
        self.active_at_unload = self.registry.owner_for(self)


@pytest.fixture
def host(mocker):
    """创建真实管理器，避免启动任务池、MCP 和数据服务。"""
    manager = PluginManager()
    mocker.patch("core.plugin.manager.PluginIdentity").return_value.load_or_create_id.return_value = "A"
    mocker.patch("core.plugin.manager.get_language_manager")
    mocker.patch("core.plugin.manager.get_framework_event_journal")
    mocker.patch.object(manager, "_auto_register_plugin_api")
    mocker.patch.object(manager, "_create_plugin_services",
                        side_effect=lambda _: PluginServices(None, None, None, None))
    registry = CommandRegistry(Mock())
    manager.bind_command_backend(registry)
    return SimpleNamespace(manager=manager, registry=registry)


@pytest.mark.parametrize("phase", ["constructor", "loaded", "api", "event"])
def test_loader_failure_is_atomic(host, tmp_path, mocker, phase):
    """T08 构造、钩子或后续注册失败时，任何部分声明都不可用。"""
    captured = []

    class Broken(SavePlugin):
        """先获取服务和句柄，再模拟某个阶段抛错。"""

        def __init__(self, services):
            super().__init__(services)
            captured.append(self)
            if phase == "constructor":
                raise RuntimeError

        def on_plugin_loaded(self):
            """加载期间检查命令尚不可见。"""
            assert host.registry.owner_for(self) is None
            if phase == "loaded":
                raise RuntimeError

    if phase == "api":
        host.manager._auto_register_plugin_api.side_effect = RuntimeError
    if phase == "event":
        mocker.patch("core.plugin.manager.get_framework_event_journal").return_value.record.side_effect = RuntimeError
    with pytest.raises(RuntimeError):
        host.manager._initialize_plugin_instance(Broken, tmp_path)
    assert host.registry.owner_for(captured[0]) is None
    captured[0].handle.dispose()
    captured[0].commands.invalidate()
    host.registry.changed.assert_not_called()


def test_freeze_precedes_cleanup_and_old_handle_is_harmless(host, tmp_path, mocker):
    """T07 任务清理、卸载和旧句柄都不能在新代次操作。"""
    manager = host.manager
    first = manager._initialize_plugin_instance(SavePlugin, tmp_path)
    first.registry = host.registry
    initial = host.registry.owner_for(first)
    observed = []
    mocker.patch("core.plugin.manager.PluginCleanup.cancel_tasks",
                 side_effect=lambda plugin: observed.append(host.registry.owner_for(plugin)))
    mocker.patch.object(manager, "load_plugins")
    manager.reload_plugins()
    assert observed == [None] and first.active_at_unload is None
    second = manager._initialize_plugin_instance(SavePlugin, tmp_path)
    first.handle.dispose()
    first.commands.invalidate()
    current = host.registry.owner_for(second)
    assert current.plugin_id == initial.plugin_id and current.generation > initial.generation
    assert host.registry.entries(current)[0].handler is second.save
    assert not host.registry.entries(initial)
    assert not manager.get_all_apis()


@pytest.mark.parametrize("operation", ["replace", "unregister", "detach", "release", "disconnect"])
def test_explicit_removal_is_idempotent(host, tmp_path, operation):
    """手工替换或注销不重复调用初始化钩子，移动和退出也冻结旧声明。"""
    manager = host.manager
    plugin = manager._initialize_plugin_instance(SavePlugin, tmp_path)
    plugin.registry = host.registry
    new = SimpleNamespace(plugin_id="A", plugin_name="替代", on_plugin_loaded=Mock())
    actions = {
        "replace": lambda: manager.register_plugin(new),
        "unregister": lambda: manager.unregister_plugin(plugin.plugin_name),
        "detach": lambda: manager._detach_plugin(plugin),
        "release": lambda: manager.release_plugin_resources("A"),
        "disconnect": lambda: manager.bind_command_backend(None),
    }
    assert host.registry.owner_for(plugin) is not None
    actions[operation]()
    assert host.registry.owner_for(plugin) is None
    new.on_plugin_loaded.assert_not_called()
    plugin.handle.dispose()
    if operation == "replace":
        manager._detach_plugin(plugin)
        assert manager.get_plugin_by_id("A") is new


def test_old_constructors_and_absent_backend(host, tmp_path):
    """T09 旧无参入口和不带桌面后端的宿主都能正常加载。"""
    class OldPlugin:
        """模拟旧入口不声明 services 参数。"""

        plugin_name = "老版本"

        def on_plugin_loaded(self):
            """在加载时访问注入的可选字段。"""
            self.commands = self._services.commands

    manager = host.manager
    manager.bind_command_backend(None)
    assert manager._initialize_plugin_instance(OldPlugin, tmp_path).commands is None
    assert manager._initialize_plugin_instance(SavePlugin, tmp_path).commands is None
    manager.bind_command_backend(host.registry)
    assert manager._initialize_plugin_instance(OldPlugin, tmp_path).commands is not None
