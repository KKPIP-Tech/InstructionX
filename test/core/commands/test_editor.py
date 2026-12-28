"""T16–T19 纯草稿，验证用户确认之前不能发布，确认后不能遗留半次转移。"""

import pytest

from core.commands.bindings import Command
from core.commands.builtins import FULL_SCREEN, SAVE, SKILLS_PANEL
from core.commands.editor import BindingDraft, EditError
from core.commands.policy import Problem
from core.commands.preferences import Document, EXTENDED_WAIT_MS, decode, defaults
from ui.shortcuts.codec import parse, portable


FIRST = "plugin/A/one"
SECOND = "plugin/B/two"
WINDOW = "window"
KEY = parse("F8")
PREFIX = parse("Ctrl+K")
ONE = parse("Ctrl+K, Ctrl+F")
TWO = parse("Ctrl+K, Ctrl+X")
ITEMS = (
    Command(FIRST, (ONE, KEY), "A"), Command(SECOND, (ONE,), "B"),
    Command(WINDOW), Command(SAVE, (parse("Ctrl+S"),), fixed=True),
    Command(FULL_SCREEN, (parse("F11"),), fixed=True), Command(SKILLS_PANEL, (parse("F12"),), fixed=True),
)


def _draft(data=None):
    doc = Document() if data is None else decode(data, parse)
    return BindingDraft(doc, {x.id: x for x in ITEMS}, lambda cmd, key: None)


def test_global_transfer_covers_each_scope_and_preserves_other_aliases():
    """同一首段可能影响多个互斥插件，预览不写，接受后一次得到完整差异。"""
    draft = _draft()
    proposal = draft.preview(WINDOW, PREFIX)
    assert proposal.transfer
    assert [x.id for x in proposal.changes] == [WINDOW, FIRST, SECOND]
    assert not draft.changes
    assert draft.encode(portable) == defaults()
    draft.accept(proposal)
    assert draft.overrides == {WINDOW: (PREFIX,), FIRST: (KEY,), SECOND: ()}
    assert draft.encode(portable)["overrides"] == {WINDOW: ["Ctrl+K"], FIRST: ["F8"], SECOND: []}
    assert draft.base.raw == defaults()
    with pytest.raises(EditError, match="stale"):
        draft.accept(proposal)
    draft.reset_all()
    assert not draft.dirty and draft.encode(portable) == defaults()


def test_partial_transfer_cannot_use_an_old_preview():
    """目录变化后原来的转移确认作废，现有草稿保持原样。"""
    draft = _draft()
    old = draft.preview(WINDOW, ONE)
    draft.rebase(draft.commands, 2)
    with pytest.raises(EditError, match="stale"):
        draft.accept(old)
    assert not draft.dirty
    draft.remove(FIRST, ONE)
    draft.accept(draft.preview(FIRST, TWO))
    assert draft.requested(FIRST) == (KEY, TWO)
    assert draft.requested(SECOND) == (ONE,)
    draft.rebase({k: v for k, v in draft.commands.items() if k != FIRST})
    with pytest.raises(EditError, match="missing"):
        draft.encode(portable)
    draft.reset(FIRST)
    assert not draft.dirty


def test_reject_self_prefix_duplicate_and_noop():
    """备选可共享前缀，同一命令中不能重复、互相遮挡、用同键替换产生无谓覆盖。"""
    draft = _draft()
    draft.accept(draft.preview(FIRST, KEY, KEY))
    assert not draft.dirty
    draft.accept(draft.preview(FIRST, TWO))
    assert draft.requested(FIRST) == (ONE, KEY, TWO)
    with pytest.raises(EditError, match="duplicate"):
        draft.preview(FIRST, TWO)
    with pytest.raises(EditError, match="overlap"):
        draft.preview(FIRST, PREFIX)
    with pytest.raises(EditError, match="stale"):
        draft.remove(FIRST, PREFIX)
    assert draft.requested(FIRST) == (ONE, KEY, TWO)


@pytest.mark.parametrize("command_id", [SAVE, SKILLS_PANEL, FULL_SCREEN])
def test_fixed_keys_are_read_only_and_cannot_transfer(command_id):
    """固定操作不允许新增、替换、重置或转移。"""
    draft = _draft()
    key, = draft.requested(command_id)
    for action in (lambda: draft.preview(command_id, KEY), lambda: draft.remove(command_id),
                   lambda: draft.reset(command_id), lambda: draft.preview(WINDOW, key)):
        with pytest.raises(EditError) as caught:
            action()
        assert caught.value.reason == Problem.FIXED
    assert not draft.dirty


def test_repair_does_not_erase_missing_plugins_or_extensions():
    """明确清除坏项以外的未知命令与字段保留，重置全部只重置已知范围。"""
    data = {"version": 1, "overrides": {SAVE: [], "gone": ["f7"], "bad": False, FIRST: []},
            "extra": {"retain": [1]}}
    draft = _draft(data)
    draft.reset_all()
    assert draft.invalid == {"bad"}
    draft.wait_ms = EXTENDED_WAIT_MS
    output = draft.encode(portable)
    assert output["overrides"] == {"gone": ["f7"], "bad": False}
    assert output["extra"] == data["extra"] and output["timeout_ms"] == EXTENDED_WAIT_MS
    draft.reset("bad")
    draft.reset("gone")
    assert draft.encode(portable)["overrides"] == {}
    assert SAVE in data["overrides"]


def test_invalid_timeout_falls_back_until_explicit_restore():
    """损坏的等待时间只在用户明确恢复时清理，其他字段不受影响。"""
    data = {**defaults(), "timeout_ms": "invalid"}
    draft = _draft(data)
    assert not draft.dirty and draft.base.invalid_wait and draft.encode(portable) == data
    draft.reset_all()
    assert draft.dirty and draft.encode(portable) == defaults()


@pytest.mark.parametrize("value", [1500.0, 0, -1, True, None])
def test_timeout_must_be_an_allowed_integer(value):
    """使用严格类型约束，避免 bool 与数字、浮点数和整数隐式相等。"""
    draft = _draft()
    draft.wait_ms = value
    with pytest.raises(EditError, match="invalid"):
        draft.encode(portable)
