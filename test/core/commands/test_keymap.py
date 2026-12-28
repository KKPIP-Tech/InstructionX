"""T10、T11 校验同域、互斥、优先级与系统保留键。"""

from itertools import permutations

import pytest

from core.commands.bindings import Command, Relation
from core.commands.keymap import Keymap
from core.commands.policy import KeyboardPolicy, Problem


PLUGINS = (
    Command("A.format", ((1,), (2,)), "A"),
    Command("B.format", ((1,), (2,)), "B"),
    Command("A.export", ((1,), (3,)), "A"),
    Command("global", ((2,), (4,))),
)


def _plan(commands, overrides=None):
    return Keymap(commands, overrides or {}, lambda cmd, key: None)


def test_all_registration_orders_yield_same_winners():
    """同级冲突只暂停冲突键，框架默认键优先，各插件之间不相互影响。"""
    for ordered in permutations(PLUGINS):
        plan = _plan(ordered)
        assert plan.scene(None) == {"global": ((2,), (4,))}
        assert plan.scene("A") == {"global": ((2,), (4,)), "A.export": ((3,),)}
        assert plan.scene("B") == {"global": ((2,), (4,)), "B.format": ((1,),)}
        assert len(plan.collisions) == 3
        assert all(c.relation == Relation.EXACT for c in plan.collisions)


def test_user_binding_only_shadows_framework_in_its_scene():
    """升级新增全局默认键撞到 B 的显式覆盖，框架只在 B 中避让。"""
    plan = _plan(PLUGINS, {"B.format": ((2,),)})
    assert plan.scene("B") == {"B.format": ((2,),), "global": ((4,),)}
    assert plan.scene("A")["global"] == ((2,), (4,))
    assert plan.scene(None)["global"] == ((2,), (4,))
    assert plan.scene("C")["global"] == ((2,), (4,))


def test_same_prefix_only_blocks_with_shortcut():
    """两条连续键共用同一首段，存在独立单键时按命令作用域暂停。"""
    chord = Command("long", ((1, 2), (1, 3)), "B")
    assert not _plan([chord]).collisions
    short = Command("single", ((1,), (4,)), "B")
    plan = _plan([short, chord])
    assert len(plan.collisions) == 2
    assert all(pair.relation == Relation.PREFIX for pair in plan.collisions)
    assert plan.scene("B") == {"single": ((4,),)}
    assert _plan([short, chord], {"single": ()}).scene("B") == {"long": chord.defaults}


def test_fixed_key_cannot_be_overridden_even_by_bad_input():
    """防御直接构建异常解析输入。固定命令本身也忽略用户覆盖。"""
    fixed = Command("locked", ((1,),), fixed=True)
    plan = _plan([fixed, PLUGINS[0]], {"locked": (), "A.format": ((1,),)})
    assert plan.scene("A") == {"locked": ((1,),)}


@pytest.mark.parametrize(("platform", "desktop", "keys"), [
    ("win32", "", ("Meta+L", "Alt+Tab", "Ctrl+Esc", "Ctrl+Alt+Del", "Ctrl+Shift+Esc")),
    ("darwin", "", ("Ctrl+H", "Ctrl+Space", "Ctrl+Alt+Esc", "Ctrl+Shift+4", "Meta+Space")),
    ("linux", "GNOME", ("Meta+L", "Alt+F2", "Alt+F4", "Ctrl+Alt+T", "Ctrl+Alt+F1")),
    ("linux", "KDE", ("Meta+Space", "Ctrl+F2", "Alt+Space", "Ctrl+Esc", "Ctrl+Alt+L")),
    ("linux", "sway", ("Meta+Q", "Alt+Tab", "Ctrl+Alt+F3", "Print", "Ctrl+Space")),
])
def test_desktop_system_chords_rejected_in_both_positions(platform, desktop, keys):
    """桌面占用、输入法和 AltGr 组合不能做单键、连续键首段或后缀。"""
    for session in ("wayland", "xcb"):
        policy = KeyboardPolicy(platform, desktop, session, frozenset(("F8",)))
        for key in (*keys, "F8"):
            for steps in ((key,), (key, "Ctrl+F"), ("Ctrl+K", key)):
                assert policy.reason("plugin/A/run", steps) == Problem.SYSTEM
        assert policy.reason("plugin/A/run", ("Ctrl+K", "Ctrl+F")) is None


@pytest.mark.parametrize("key", ("Ctrl+S", "Ctrl+Z", "Ctrl+Y", "Ctrl+Shift+Z", "F11", "F12"))
def test_protected_chords_and_suffixes(key):
    """宿主固定操作和常用撤销键不能转移，后缀也不能借用。"""
    for platform in ("win32", "darwin", "linux"):
        policy = KeyboardPolicy(platform)
        assert policy.reason("plugin/A/run", (key,))
        assert policy.reason("plugin/A/run", ("F7", key))


@pytest.mark.parametrize("key", ("A", "Shift+X", "Esc", "Left", "Space", "Ctrl+Return", "Del"))
def test_do_not_capture_typing_or_navigation(key):
    """不可把字符、方向、换行、删除当作主窗首段或后缀。"""
    assert KeyboardPolicy("linux").reason("plugin/A/run", (key,)) == Problem.INPUT
