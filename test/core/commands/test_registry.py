"""验证插件命令暂存、代次隔离和无 GUI 导入，避免引入额外插件生命周期。"""

import gc
import subprocess
import sys
from unittest.mock import Mock
from weakref import ref

import pytest

from core.commands.builtins import SAVE
from core.commands.registry import CommandRegistry
from core.interfaces import PluginServices


def test_interface_import_without_gui():
    """纯契约和命令注册表可以独立加载，无 PySide6 运行时依赖。"""
    result = subprocess.run([
        sys.executable, "-c",
        "import sys, core.interfaces, core.commands.registry; "
        "assert not any(k.startswith('PySide6') for k in sys.modules)",
    ], capture_output=True, check=False, timeout=20)
    assert result.returncode == 0, result.stderr
    assert PluginServices(None, None, None, None).commands is None


def test_disposal_never_revokes_another_entry():
    """同 ID 的新声明不受旧句柄影响，完成加载后只能刷新或撤销。"""
    changed = Mock()
    host = CommandRegistry(changed)
    plugin = Mock()
    with host.loading("A") as batch:
        service = batch.commands
        first = service.provide_save(Mock())
        with pytest.raises(ValueError):
            service.provide_save(Mock())
        first.dispose()
        with pytest.raises(TypeError):
            service.provide_save(None)
        second = service.provide_save(plugin.save)
        service.invalidate()
        first.dispose()
        changed.assert_not_called()
        batch.publish(plugin)
    assert host.owner_for(plugin) == batch.owner
    assert [item.id for item in host.entries(batch.owner)] == [SAVE]
    changed.assert_called_once_with()
    with pytest.raises(RuntimeError):
        service.provide_save(Mock())
    second.dispose()
    second.dispose()
    assert host.entries(batch.owner) == ()
    assert changed.call_count == 2


def test_reload_freezes_old_callbacks_and_handles():
    """替换时清空旧处理器，即便保存着旧服务和句柄，旧实例也能回收。"""
    changed = Mock()
    host = CommandRegistry(changed)
    old, new = Mock(), Mock()
    old_ref = ref(old)
    with host.loading("A") as previous:
        handle = previous.commands.provide_save(old.save)
        previous.publish(old)
    with host.loading("A") as current:
        current.commands.provide_save(new.save)
        current.publish(new)
    changed.reset_mock()
    handle.dispose()
    previous.commands.invalidate()
    host.revoke("A", old)
    del old
    gc.collect()
    assert old_ref() is None
    assert host.entries(previous.owner) == ()
    assert host.entries(current.owner)[0].handler is new.save
    changed.assert_not_called()
    host.clear()
    host.clear()
    changed.assert_called_once_with()


def test_partial_registration_and_shutdown_never_publish():
    """初始化异常只回滚自己的暂存项，批量关闭同时冻结仍在构造的插件。"""
    host = CommandRegistry(Mock())
    first = Mock()
    with host.loading("A") as stable:
        stable.commands.provide_save(first.save)
        stable.publish(first)
    with pytest.raises(LookupError), host.loading("A") as incomplete:
        incomplete.commands.provide_save(Mock())
        raise LookupError
    assert host.owner_for(first) == stable.owner
    assert not host.entries(incomplete.owner)
    with host.loading("B") as batch:
        batch.commands.provide_save(Mock())
        host.clear()
        batch.publish(Mock())
    assert not host.entries(batch.owner)
    assert not host.entries(stable.owner)
