"""插件宿主从启动到就绪的计时边界，不依赖机器实际启动速度。"""

from types import SimpleNamespace

import pytest

from core.plugin_host import supervisor
from core.plugin_host.supervisor import HostConfig, HostState, PluginHost


_ORIGIN = 100.0
_STARTUP_LIMIT = 8.0
_HEARTBEAT_LIMIT = 2.0
_TICK = 0.125


@pytest.fixture
def monitored(monkeypatch, tmp_path):
    """仅替换宿主模块读到的时钟，保留真实状态机和应答处理。"""
    clock = SimpleNamespace(now=_ORIGIN)
    local_time = SimpleNamespace(monotonic=lambda: clock.now, time=lambda: _ORIGIN)
    monkeypatch.setattr(supervisor, "time", local_time)
    host = PluginHost()
    config = HostConfig(startup_timeout=_STARTUP_LIMIT, heartbeat_timeout=_HEARTBEAT_LIMIT)
    host._initialize(config, tmp_path)
    host._last_heartbeat = clock.now
    running = SimpleNamespace(pid=1, poll=lambda: None)
    return host, running, clock


@pytest.mark.parametrize("state", [HostState.STARTING, HostState.RESTARTING])
def test_loading_uses_startup_budget(monitored, state):
    """未就绪时允许加载超过心跳时限，到达启动时限后及时恢复。"""
    host, process, clock = monitored
    host._state = state
    clock.now += _HEARTBEAT_LIMIT + _TICK
    assert not host._needs_recovery(process)
    clock.now = _ORIGIN + _STARTUP_LIMIT
    assert not host._needs_recovery(process)
    clock.now += _TICK
    assert host._needs_recovery(process)


def test_ready_resets_deadline_and_enables_heartbeat(monitored):
    """重启就绪后从当前时刻计算心跳，收到后续心跳会续期。"""
    host, process, clock = monitored
    host._state = HostState.RESTARTING
    clock.now += _STARTUP_LIMIT - _TICK
    host._handle_message(process, host._generation, {"type": "ready", "plugin_id": "fixture"})
    assert host.snapshot().state == HostState.READY
    clock.now += _HEARTBEAT_LIMIT
    assert not host._needs_recovery(process)
    host._handle_message(process, host._generation, {"type": "heartbeat"})
    clock.now += _HEARTBEAT_LIMIT
    assert not host._needs_recovery(process)
    clock.now += _TICK
    assert host._needs_recovery(process)


@pytest.mark.parametrize("failure", ["exited", "reader"])
def test_restart_failures_bypass_timeout(monitored, failure):
    """子进程退出或读取失败立即恢复，停止过程中不再触发重启。"""
    host, process, _ = monitored
    host._state = HostState.RESTARTING
    if failure == "exited":
        process.poll = lambda: 1
    else:
        host._reader_failed = True
    assert host._needs_recovery(process)
    host._stopping = True
    assert not host._needs_recovery(process)
