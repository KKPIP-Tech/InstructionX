"""T16–T19 真实窗口动作、私有存储与故障补偿。"""

from copy import deepcopy
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt

from core.commands.builtins import FULL_SCREEN, MANAGE_PLUGINS, PROVIDERS, SAVE, SKILLS_PANEL
from core.commands.editor import EditError
from core.commands.policy import Problem
from core.commands.preferences import Issue, SettingsError, STORAGE_KEY, defaults
from core.display_preferences import APP_CONFIG_PLUGIN_ID
from core.interfaces import CommandResult, CommandStatus
from core.interfaces.i_data_provider import DataNamespace
from ui.shortcuts.codec import parse


OWNER = "plugin/local/run"


def _disk(host, initial=None):
    """替代数据层，对参数和广播标记做强校验，按真实顺序写入。"""
    disk = {STORAGE_KEY: deepcopy(defaults() if initial is None else initial)}

    def write(owner, key, value, namespace, *, notify):
        assert owner == APP_CONFIG_PLUGIN_ID and key == STORAGE_KEY
        assert namespace == DataNamespace.PRIVATE and not notify
        disk[key] = deepcopy(value)

    host.store.get_plugin_data.side_effect = lambda owner, key, ns, default: deepcopy(disk.get(key, default))
    host.store.set_plugin_data.side_effect = write
    host.service.load_preferences(lambda: host.store)
    return disk


def _declare(plugin):
    plugin.run = Mock(return_value=CommandResult(CommandStatus.SUCCESS))
    plugin.ready = Mock(return_value=True)
    plugin.commands.register("run", title="运行", handler=plugin.run, default_bindings=("F7",),
                             enabled_when=plugin.ready)


def _keys(host, key):
    return [x.toString() for x in host.service.actions.actions[key].shortcuts()]


def test_transfer_aliases_unbind_and_reset_survive_reload(desktop, qtbot):
    """转移普通全局操作，整份配置只写一次，按键与菜单均触发当前 owner。"""
    h = desktop
    disk = _disk(h)
    plugin = h.install("local", _declare)
    h.open(plugin)
    draft = h.service.configuration.draft()
    proposal = draft.preview(OWNER, parse("Ctrl+P"), parse("F7"))
    assert proposal.transfer and [x.id for x in proposal.changes] == [OWNER, MANAGE_PLUGINS]
    draft.accept(proposal)
    draft.accept(draft.preview(OWNER, parse("F8")))
    assert _keys(h, OWNER) == ["F7"] and not h.store.set_plugin_data.called
    h.service.apply(draft)
    assert disk[STORAGE_KEY]["overrides"] == {OWNER: ["Ctrl+P", "F8"], MANAGE_PLUGINS: []}
    assert h.store.set_plugin_data.call_count == 1
    h.service.load_preferences(lambda: h.store)
    assert _keys(h, OWNER) == ["Ctrl+P", "F8"] and not _keys(h, MANAGE_PLUGINS)
    qtbot.keyClick(plugin.page, Qt.Key.Key_F7)
    assert not plugin.run.called
    qtbot.keyClick(plugin.page, Qt.Key.Key_P, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClick(plugin.page, Qt.Key.Key_F8)
    h.service.actions.actions[OWNER].trigger()
    assert plugin.run.call_count == 3
    draft = h.service.configuration.draft()
    draft.reset_all()
    h.service.apply(draft)
    assert disk[STORAGE_KEY] == defaults()
    assert _keys(h, OWNER) == ["F7"] and _keys(h, MANAGE_PLUGINS) == ["Ctrl+P"]


def test_reinstalled_plugins_do_not_inherit_by_name(desktop):
    """改名或按同 ID 重载恢复原键，不按插件名猜测新安装身份。"""
    h = desktop
    disk = _disk(h, {"version": 1, "overrides": {OWNER: ["F8"]}})
    old = h.install("local", _declare)
    old.plugin_name = "重命名"
    h.open(old)
    assert _keys(h, OWNER) == ["F8"]
    h.service.registry.revoke("local", old)
    new = h.install("new", _declare)
    new.plugin_name = old.plugin_name
    h.open(new)
    assert _keys(h, "plugin/new/run") == ["F7"]
    same = h.install("local", _declare)
    h.open(same)
    assert _keys(h, OWNER) == ["F8"]
    h.service.registry.revoke("local", same)
    draft = h.service.configuration.draft()
    draft.reset(OWNER)
    h.service.apply(draft)
    assert disk[STORAGE_KEY] == defaults()


def test_older_user_binding_only_shadows_framework_for_that_plugin(desktop):
    """新增全局默认键在该页失效，禁用胜者后不允许落回其他动作。"""
    h = desktop
    _disk(h, {"version": 1, "overrides": {OWNER: ["Ctrl+L"]}})
    plugin = h.install("local", _declare)
    h.open(plugin)
    assert not _keys(h, PROVIDERS) and _keys(h, OWNER) == ["Ctrl+L"]
    plugin.ready.return_value = False
    plugin.commands.invalidate()
    assert not _keys(h, PROVIDERS) and not _keys(h, OWNER)
    h.open(h.b)
    assert _keys(h, PROVIDERS) == ["Ctrl+L"]


@pytest.mark.parametrize("fault", ["write", "qt", "compensation"])
def test_failed_transfer_restores_actual_actions_and_permits_retry(desktop, monkeypatch, fault):
    """安装已部分生效时失败仍能恢复；补偿也失败时只允许重试自己的未完成写入。"""
    h = desktop
    disk = _disk(h)
    draft = h.service.configuration.draft()
    draft.accept(draft.preview(PROVIDERS, parse("Ctrl+P")))
    actions = h.service.actions
    install = actions.install
    write = h.store.set_plugin_data.side_effect

    def break_install(bindings):
        install(bindings)
        if fault == "compensation":
            h.store.set_plugin_data.side_effect = OSError()
        raise RuntimeError()

    with monkeypatch.context() as patch:
        if fault == "write":
            h.store.set_plugin_data.side_effect = OSError()
        else:
            patch.setattr(actions, "install", break_install)
        with pytest.raises(SettingsError) as caught:
            h.service.apply(draft)
    assert caught.value.issue == {"qt": Issue.INSTALL, "write": Issue.WRITE,
                                  "compensation": Issue.COMPENSATION}[fault]
    assert draft.dirty and draft.base is h.service.configuration.document
    assert _keys(h, MANAGE_PLUGINS) == ["Ctrl+P"] and _keys(h, PROVIDERS) == ["Ctrl+L"]
    assert (disk[STORAGE_KEY] == defaults()) == (fault != "compensation")
    h.store.set_plugin_data.side_effect = write
    h.service.apply(draft)
    assert not _keys(h, MANAGE_PLUGINS) and _keys(h, PROVIDERS) == ["Ctrl+L", "Ctrl+P"]
    assert h.service.configuration.document.raw == disk[STORAGE_KEY]


def test_changed_catalog_before_and_during_commit(desktop):
    """即使新实例声明的键相同，也不能将旧确认提交给它；写入时变更触发补偿。"""
    h = desktop
    disk = _disk(h)
    initial = h.service.configuration.draft()
    initial.remove(PROVIDERS)
    plugin = h.install("local", _declare)
    with pytest.raises(EditError, match="stale"):
        h.service.apply(initial)
    assert not h.store.set_plugin_data.called
    initial.rebase(h.service.catalog.commands, h.service.catalog.revision)
    write = h.store.set_plugin_data.side_effect

    def revoke(*args, **kwargs):
        write(*args, **kwargs)
        h.service.registry.revoke("local", plugin)

    h.store.set_plugin_data.side_effect = revoke
    with pytest.raises(SettingsError) as caught:
        h.service.apply(initial)
    assert caught.value.issue == Issue.INSTALL
    assert disk[STORAGE_KEY] == defaults() and _keys(h, PROVIDERS) == ["Ctrl+L"]


def test_fixed_and_reserved_keys_from_disk_or_recorder(desktop):
    """隔离坏条目、拒绝占用保留键或系统组合、禁止空序列与未知键。"""
    h = desktop
    disk = _disk(h, {"version": 1, "overrides": {
        SAVE: [], FULL_SCREEN: [], SKILLS_PANEL: [], PROVIDERS: ["Ctrl+S", "F8", "Alt+F4"],
        MANAGE_PLUGINS: ["F6, F7, F8"]}})
    assert _keys(h, FULL_SCREEN) == ["F11"] and _keys(h, SKILLS_PANEL) == ["F12"]
    assert _keys(h, PROVIDERS) == ["F8"] and _keys(h, MANAGE_PLUGINS) == ["Ctrl+P"]
    draft = h.service.configuration.draft()
    assert draft.invalid == {SAVE, FULL_SCREEN, SKILLS_PANEL, MANAGE_PLUGINS}
    for name in ("Ctrl+S", "Ctrl+Z", "F11", "F12", "Ctrl+C", "Ctrl+F", "Alt+F4"):
        with pytest.raises(EditError):
            draft.preview(MANAGE_PLUGINS, parse(name))
    for key in ((), (0,), (1, 2, 3)):
        assert h.service.catalog.check(PROVIDERS, key) == Problem.INVALID
    assert disk[STORAGE_KEY] == draft.base.raw and not h.store.set_plugin_data.called


def test_restore_after_transfer_requires_resolving_new_collision(desktop, qtbot):
    """单项重置不能悄悄把同键交给两个操作。确认转回后才写盘并替换动作。"""
    h = desktop
    stored = {"version": 1, "overrides": {MANAGE_PLUGINS: [], OWNER: ["Ctrl+P"]}}
    disk = _disk(h, stored)
    plugin = h.install("local", _declare)
    h.open(plugin)
    draft = h.service.configuration.draft()
    draft.reset(MANAGE_PLUGINS)
    with pytest.raises(EditError, match="overlap"):
        h.service.apply(draft)
    assert draft.dirty and not h.store.set_plugin_data.called
    assert disk[STORAGE_KEY] == stored
    assert _keys(h, OWNER) == ["Ctrl+P"] and not _keys(h, MANAGE_PLUGINS)
    qtbot.keyClick(plugin.page, Qt.Key.Key_P, Qt.KeyboardModifier.ControlModifier)
    assert plugin.run.call_count == 1
    key = parse("Ctrl+P")
    proposal = draft.preview(MANAGE_PLUGINS, key, key)
    assert proposal.transfer
    draft.accept(proposal)
    h.service.apply(draft)
    assert h.store.set_plugin_data.call_count == 1
    assert _keys(h, MANAGE_PLUGINS) == ["Ctrl+P"] and not _keys(h, OWNER)
    assert disk[STORAGE_KEY]["overrides"] == {MANAGE_PLUGINS: ["Ctrl+P"], OWNER: []}
