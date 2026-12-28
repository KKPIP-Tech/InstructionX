"""插件自定义命令不参与工具注册，配置可见范围与当前动作范围分离。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt

from core.commands.builtins import MANAGE_PLUGINS, SAVE
from core.commands.policy import Problem
from core.interfaces import CommandResult, CommandStatus
from ui.shortcuts.codec import parse, portable


def _register(plugin, key="format", defaults=("F7",), title_key=None, predicate=None):
    plugin.run = Mock(return_value=CommandResult(CommandStatus.SUCCESS))
    plugin.registration = plugin.commands.register(
        key, title="格式化", handler=plugin.run, title_key=title_key,
        default_bindings=defaults, enabled_when=predicate,
    )


def _keys(action):
    return [item.toString() for item in action.shortcuts()]


def test_inactive_plugins_share_keys_without_creating_pages(desktop, qtbot):
    """T10 同名不同 UUID 同用 F7，动作随挂载切换，旧菜单触发无效。"""
    h = desktop
    left, right = [h.install(key, _register) for key in ("one", "two")]
    host = h.service
    first, second = "plugin/one/format", "plugin/two/format"
    assert {first, second} <= host.catalog.commands.keys()
    assert not ({first, second} & host.actions.actions.keys())
    assert left.roots == right.roots == 0
    assert not host.menu.operations.menuAction() in h.window._menu_edit.actions()
    h.open(left)
    stale, = host.menu.operations.actions()
    assert stale is host.actions.actions[first]
    qtbot.keyClick(left.page, Qt.Key.Key_F7)
    assert left.run.call_count == 1 and not right.run.called
    h.window._on_skill_clicked(right)
    stale.triggered[bool].emit(False)
    assert not right.run.called and left.run.call_count == 1
    right.page.setFocus()
    qtbot.keyClick(right.page, Qt.Key.Key_F7)
    ctx = right.run.call_args.args[0]
    assert ctx.owner == right.owner and ctx.command_id == second and ctx.root is right.page
    assert first not in host.actions.actions and not host.catalog.keymap.collisions
    right.registration.dispose()
    assert not host.menu.operations.actions()
    assert host.menu.operations.menuAction() not in h.window._menu_edit.actions()


def test_equal_conflicts_other_aliases_and_explicit_action(desktop, qtbot):
    """冲突仅停用同键，菜单和未碰撞的备选键仍工作，移除后自动复原。"""
    h = desktop
    other = Mock(return_value=CommandResult(CommandStatus.NO_CHANGES))

    def declare(plugin):
        _register(plugin, defaults=("F8", "F7", "f7"))
        plugin.other = plugin.commands.register("export", title="导出", handler=other,
                                                default_bindings=("f8",))

    page = h.install("a", declare)
    h.open(page)
    action, collision = h.service.menu.operations.actions()
    assert _keys(action) == ["F7"] and _keys(collision) == []
    qtbot.keyClick(page.page, Qt.Key.Key_F8)
    assert not page.run.called and not other.called
    collision.trigger()
    assert other.call_count == 1
    qtbot.keyClick(page.page, Qt.Key.Key_F7)
    assert page.run.call_count == 1
    page.other.dispose()
    assert _keys(action) == ["F8", "F7"]
    qtbot.keyClick(page.page, Qt.Key.Key_F8)
    assert page.run.call_count == 2


def test_system_reserved_and_framework_defaults_never_leak(desktop):
    """系统键、固定键、标准编辑行为、非法长序列和框架现有默认键均不装入插件。"""
    h = desktop
    unsafe = ("Ctrl+S", "Ctrl+Z", "F11", "F12", "Alt+F4", "Ctrl+K, F11", "F6,F7,F8",
              "Ctrl+P", "Ctrl+C", "Ctrl+F", "A", "Ctrl+K, Ctrl+F")
    page = h.install("cmd", lambda item: _register(item, defaults=unsafe))
    h.open(page)
    host = h.service
    action, = host.menu.operations.actions()
    key = "plugin/cmd/format"
    assert not action.shortcuts()
    assert host.catalog.keymap.scene("cmd")[key] == (parse("Ctrl+K, Ctrl+F"),)
    assert key in host.catalog.malformed
    assert host.catalog.keymap.rejected[key, parse("Ctrl+S")] == Problem.FIXED
    assert host.catalog.keymap.rejected[key, parse("Alt+F4")] == Problem.SYSTEM
    assert _keys(host.actions.actions[MANAGE_PLUGINS]) == ["Ctrl+P"]
    assert portable(host.catalog.commands[SAVE].defaults[0]) == "Ctrl+S"
    action.trigger()
    assert page.run.call_count == 1


def test_renaming_and_translation_keep_identity_and_never_invoke_inactive_predicate(desktop):
    """T17 设置目录包含所有声明，未打开的插件不调用谓词也不提前构建页面。"""
    h = desktop
    translate = Mock(return_value="format")
    enabled = Mock(return_value=False)

    def declare(plugin):
        plugin._services = SimpleNamespace(localization=SimpleNamespace(tr=translate))
        _register(plugin, title_key=("menu", "format"), predicate=enabled)

    plugin = h.install("owner", declare)
    key = "plugin/owner/format"
    assert h.service.catalog.captions[key].title == "格式化"
    h.open(h.a)
    enabled.assert_not_called()
    plugin.plugin_name = "Changed"
    translate.return_value = "Format"
    h.service.retranslate()
    assert h.service.catalog.captions[key].plugin == "Changed" and not plugin.roots
    h.open(plugin)
    action, = h.service.menu.operations.actions()
    assert action.text() == "Format" and not action.isEnabled() and not action.shortcuts()
    enabled.return_value = True
    plugin.commands.invalidate()
    assert _keys(action) == ["F7"]
    translate.return_value = "ERROR_TEXT"
    h.service.retranslate()
    assert action.text() == "格式化" and action is h.service.actions.actions[key]


@pytest.mark.parametrize("local_id", ["", "a/b", "plugin/other/delete", "x y", "..", None])
def test_invalid_or_repeated_local_id_cannot_shadow_other_owners(desktop, local_id):
    """命令不能跨安装指定身份，加载结束后禁止追加。"""
    with desktop.service.registry.loading("id") as batch:
        declare = batch.commands.register
        with pytest.raises(ValueError):
            declare(local_id, title="操作", handler=Mock())
        declare("run", title="操作", handler=Mock())
        with pytest.raises(ValueError):
            declare("run", title="操作", handler=Mock())
        with pytest.raises(ValueError):
            declare("blank", title="   ", handler=Mock())
        with pytest.raises(TypeError):
            declare("other", title="操作", handler=Mock(), default_bindings="Ctrl+K")
    with pytest.raises(RuntimeError):
        declare("run", title="操作", handler=Mock())
