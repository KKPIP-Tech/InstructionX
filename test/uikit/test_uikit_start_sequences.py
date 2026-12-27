"""逐步核对内置 start 的本地化与插件私有注册，覆盖跨插件交错。"""

from itertools import permutations

from InstructionX_UIKit import set_language, translation_catalog
from InstructionX_UIKit.blueprint import NodeRegistry, NodeSpec
from InstructionX_UIKit.i18n import locale_for


_PRIVATE_A = "sequence-test-a"
_PRIVATE_B = "sequence-test-b"
_REGISTER = {"a+": _PRIVATE_A, "b+": _PRIVATE_B}
_UNREGISTER = {"a-": _PRIVATE_A, "b-": _PRIVATE_B}
_LANGUAGES = ("en", "zh")
_PAIRS = (("a+", "a-"), ("b+", "b-"), _LANGUAGES)
# 六事件共 6! 种排列，每对只允许先注册再注销或先英文再中文。
_EXPECTED_ORDERS = 90


def _orders():
    """独立重建 check-invariants 的事件顺序，不依赖技能包或外部文件。"""
    events = (*_REGISTER, *_UNREGISTER, *_LANGUAGES)
    for order in permutations(events):
        if all(order.index(first) < order.index(last) for first, last in _PAIRS):
            yield order


def _verify(registry, private, language):
    """全局与未注册命名空间跟随语言，已注册对象只对所属插件可见。"""
    default = registry.spec("start")
    assert default.owner is None
    assert default.title == translation_catalog(language)["blueprint.start"]
    for owner in _REGISTER.values():
        spec = registry.spec("start", owner=owner)
        if owner in private:
            assert spec is private[owner]
            assert spec.owner == owner and spec.title == owner
        else:
            assert spec == default and spec is not default
        node = registry.create("start", owner=owner)
        assert node.type_name == "start" and node.title == spec.title


def _replay(registry, order):
    """对每次写入和语言切换立即检查，避免只验证最终空状态。"""
    private = {}
    language = "zh"
    set_language(language)
    _verify(registry, private, language)
    for event in order:
        if event in _LANGUAGES:
            language = event
            set_language(language)
        elif event in _REGISTER:
            owner = _REGISTER[event]
            private[owner] = NodeSpec("start", owner, "测试")
            registry.register(private[owner], owner=owner)
        else:
            owner = _UNREGISTER[event]
            assert registry.unregister("start", owner=owner)
            del private[owner]
        _verify(registry, private, language)
    assert not private


def test_start_registration_and_language_orders(qapp):
    """验证两个插件的注册、注销和两次语言切换的全部合法交错。"""
    registry = NodeRegistry.instance()
    previous = locale_for(None)
    orders = list(_orders())
    assert len(orders) == len(set(orders)) == _EXPECTED_ORDERS
    try:
        for order in orders:
            try:
                _replay(registry, order)
            except AssertionError as error:
                raise AssertionError(f"失败顺序 {order}") from error
    finally:
        for owner in _REGISTER.values():
            registry.clear_owner(owner)
        set_language(previous)
