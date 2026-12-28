"""窗口命令的完整序列比较、继承、清除与 Qt 往返。"""

import pytest

from core.commands.bindings import Relation, compare, effective
from ui.shortcuts.codec import parse, portable, to_qt


@pytest.mark.parametrize(("left", "right", "expected"), [
    ("Ctrl+S", "ctrl+s", Relation.EXACT),
    ("Ctrl+Shift+F", "shift+ctrl+f", Relation.EXACT),
    ("Ctrl+K", "Ctrl+K, Ctrl+F", Relation.PREFIX),
    ("Ctrl+K,Ctrl+C", "Ctrl+K", Relation.PREFIX),
    ("Ctrl+K, Ctrl+C", "Ctrl+K, Ctrl+F", Relation.DISTINCT),
    ("Ctrl+K, Ctrl+F", "Ctrl+K, Ctrl+F", Relation.EXACT),
    ("Ctrl+K, Ctrl+F", "Ctrl+F", Relation.DISTINCT),
    ("Ctrl+Shift+F", "Ctrl+F", Relation.DISTINCT),
])
def test_scope_before_sequence(left, right, expected):
    """框架覆盖所有挂载场景；插件间即使两键或前缀相同也互斥。"""
    first, second = parse(left), parse(right)
    assert compare(first, second) == compare(second, first) == expected
    assert compare(first, second, None, "A") == expected
    assert compare(first, second, "A", None) == expected
    assert compare(first, second, "A", "A") == expected
    assert compare(first, second, "A", "B") == Relation.DISJOINT


def test_replacement_never_merges_with_defaults():
    """缺省、清空和全量覆盖有不同含义，保留顺序且相同组合规范化后仅保留第一次。"""
    first, second, third = map(parse, ("Ctrl+P", "Ctrl+K, Ctrl+F", "Ctrl+Shift+F"))
    assert effective((first, first), None) == (first,)
    assert effective((first,), ()) == ()
    assert effective((first,), (second, third, second)) == (second, third)
    assert effective((), (first,)) == (first,)
    assert effective((), ()) == ()


@pytest.mark.parametrize("text", ("Ctrl+,", "Ctrl+,, Ctrl+.", "Ctrl++", "F12", "Ctrl+K, Ctrl+,"))
def test_punctuation_round_trip(text):
    """逗号和加号作为主键时不能误判成空段或修饰键。"""
    sequence = parse(text)
    assert portable(sequence) == text
    assert parse(to_qt(sequence).toString()) == sequence


@pytest.mark.parametrize("text", (
    None, False, 12, "", " ", "Ctrl", "Shift", "Ctrl+", "Ctrl+K,", "Ctrl+K, xyz",
    "Ctrl+K, Ctrl+F,", "Ctrl+S\x00", "Ctrl+P, Ctrl+L, F12", "F1,F2,F3,F4,F5",
))
def test_reject_malformed_and_truncated_keys(text):
    """拒绝非文本、非法按键及 Qt 可能截断的长序列。"""
    with pytest.raises(ValueError):
        parse(text)
