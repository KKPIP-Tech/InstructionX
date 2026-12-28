"""桌面键位读取与用户编辑之间的竞态，只使用测试快照。"""

from dataclasses import replace
from threading import Event, get_ident

import pytest

from core.commands.builtins import MANAGE_PLUGINS, PROVIDERS
from core.commands.editor import EditError
from core.commands.linux_keys import Snapshot
from core.commands.policy import Problem
from ui.shortcuts import desktop as keys
from ui.shortcuts.codec import parse


def test_discovery_runs_off_gui_and_publishes_one_consistent_update(desktop, qtbot, monkeypatch):
    """扫描时不提前应用，后台只读，GUI 发布后移除冲突按键，菜单仍可用。"""
    h = desktop
    seen, start = [], Event()

    def discover(name, directory):
        seen.append((name, get_ident()))
        start.wait(4)
        return Snapshot(frozenset(("Ctrl+p", "F8", "Ctrl+K, Ctrl+C")), True)

    monkeypatch.setattr(keys, "discover", discover)
    host = h.service
    policy = replace(host.catalog.policy, platform="linux", desktop="GNOME", session="wayland")
    host.catalog.policy = policy
    draft = host.configuration.draft()
    draft.remove(PROVIDERS)
    try:
        host.desktop.check(policy)
        host.desktop.check(policy)
        assert host.desktop.pending
        with pytest.raises(EditError, match="stale"):
            host.apply(draft)
        assert not h.store.set_plugin_data.called
    finally:
        start.set()
    qtbot.waitUntil(lambda: not host.desktop.pending)
    assert len(seen) == 1 and seen[0][0] == "GNOME" and seen[0][1] != get_ident()
    assert not h.window._action_plugin_manage.shortcuts() and h.window._action_plugin_manage.isEnabled()
    assert host.catalog.keymap.rejected[MANAGE_PLUGINS, parse("Ctrl+P")] == Problem.SYSTEM
    assert host.catalog.check(PROVIDERS, parse("Ctrl+K, Ctrl+F")) == Problem.SYSTEM
    assert host.catalog.check(PROVIDERS, parse("Ctrl+U, F8")) == Problem.SYSTEM


def test_partial_discovery_keeps_previous_occupancy_until_complete(desktop, qtbot):
    """一次读取失败不能解除保护。后续完整快照可以释放已不再被桌面使用的按键。"""
    host = desktop.service
    for snapshot, expected in (
        (Snapshot(frozenset(("Ctrl+P",)), True), {"Ctrl+P"}),
        (Snapshot(frozenset(("F7",)), False), {"Ctrl+P", "F7"}),
        (Snapshot(), {"Ctrl+P", "F7"}),
        (Snapshot(complete=True), set()),
    ):
        with qtbot.waitSignal(host.desktop.updated):
            host.desktop.received.emit(snapshot)
        assert host.catalog.policy.occupied == expected
        assert host.desktop.partial == (not snapshot.complete)
    assert desktop.window._action_plugin_manage.shortcut().toString() == "Ctrl+P"
