"""T16 已转移的绑定不能在单项恢复默认时静默发生新冲突。"""

import pytest

from core.commands.bindings import Command
from core.commands.editor import BindingDraft, EditError
from core.commands.policy import Problem
from core.commands.preferences import decode, defaults
from ui.shortcuts.codec import parse, portable


_WINDOW = "app.demo"
_PLUGIN = "plugin/demo/options"
_ALIAS = "plugin/other/options"
_SINGLE = parse("F8")
_CHORD = parse("F8, Ctrl+F")


def _draft(values, commands):
    base = decode({**defaults(), "overrides": values}, parse)
    return BindingDraft(base, {entry.id: entry for entry in commands}, lambda _id, _key: None)


@pytest.mark.parametrize("new_key", ["F8", "F8, Ctrl+F"])
@pytest.mark.parametrize("restore_global", [True, False])
@pytest.mark.parametrize("inverted", [True, False])
def test_restoring_single_side_rechecks_existing_customizations(new_key, restore_global, inverted):
    """只重置原持有者时，检查双方及前缀，保留草稿，解决另一方后才允许提交。"""
    restored, current = (_WINDOW, _PLUGIN) if restore_global else (_PLUGIN, _WINDOW)
    entries = [Command(restored, (_SINGLE,), None if restore_global else "demo"),
               Command(current, (), "demo" if restore_global else None)]
    values = {restored: [], current: [new_key]}
    draft = _draft(values, reversed(entries) if inverted else entries)
    draft.reset(restored)
    with pytest.raises(EditError) as rejected:
        draft.encode(portable)
    assert rejected.value.reason == Problem.OVERLAP
    assert draft.dirty and draft.base.raw["overrides"] == values
    draft.reset(current)
    assert draft.encode(portable) == defaults()


def test_developer_conflicts_do_not_prevent_restoring_all():
    """开发者默认值本身冲突时仍允许退出自定义状态，由运行时规则处理冲突。"""
    entries = [Command(_WINDOW, (_SINGLE,)), Command(_PLUGIN, (_CHORD,), "demo")]
    draft = _draft({_WINDOW: ["F7"], _PLUGIN: []}, entries)
    draft.reset_all()
    assert draft.encode(portable) == defaults()
    assert draft.plan().scene("demo") == {_WINDOW: (_SINGLE,)}


def test_restore_does_not_conflict_across_exclusive_plugins():
    """两个插件复用前缀仍然允许恢复其中一方的默认键。"""
    entries = [Command(_PLUGIN, (_SINGLE,), "demo"), Command(_ALIAS, (), "other")]
    draft = _draft({_PLUGIN: [], _ALIAS: ["F8, Ctrl+F"]}, entries)
    draft.reset(_PLUGIN)
    assert draft.encode(portable)["overrides"] == {_ALIAS: ["F8, Ctrl+F"]}


def test_old_overlap_on_a_retained_key_does_not_block_cleanup():
    """升级前已存在的重叠没有增加新候选，解除显式覆盖允许按默认优先级消解。"""
    entries = [Command(_WINDOW, (_SINGLE,)), Command(_PLUGIN, (), "demo")]
    draft = _draft({_WINDOW: ["F8", "F7"], _PLUGIN: ["F8"]}, entries)
    draft.reset(_WINDOW)
    assert draft.encode(portable)["overrides"] == {_PLUGIN: ["F8"]}
    assert draft.plan().scene("demo") == {_PLUGIN: (_SINGLE,)}
