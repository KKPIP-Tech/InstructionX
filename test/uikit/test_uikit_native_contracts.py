"""通过宿主入口验证 UIKit 原生区域图与蓝图节点的行为。"""

import pytest
from PySide6.QtCore import QPointF, QRectF

import ui.uikit_bootstrap  # noqa: F401
from InstructionX_UIKit import set_language, set_translations, translation_catalog
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, NodeRegistry, NodeSpec
from InstructionX_UIKit.charts import ChartWidget, components
from InstructionX_UIKit.i18n import locale_for


_BOUNDS = QRectF(0, 0, 800, 600)
_SQUARE = [[0, 0], [1, 0], [1, 1], [0, 1]]
_OWNER = "native-contract-test"


def _layout(chart, option):
    """整份替换配置，按同一矩形布局，便于对比显示与点击结果。"""
    chart.set_option(option)
    renderer = chart.series_renderers[0]
    assert type(renderer) is components.MapSeriesRenderer
    renderer.layout(_BOUNDS)
    return renderer


def test_host_does_not_publish_sample_regions():
    """宿主启动后不应向组件包注入已移除的示意区域。"""
    assert "DEMO_MAP" not in components.__all__
    assert not hasattr(components, "DEMO_MAP")


@pytest.mark.parametrize("preset", [None, "demo", "china-simple", "site"])
def test_map_requires_explicit_regions(qtbot, preset):
    """旧地图名仅作标识。显式区域可命中，清空后不残留轮廓。"""
    chart = ChartWidget()
    qtbot.addWidget(chart)
    series = {"type": "map", "data": [{"name": "A", "value": 12}]}
    if preset is not None:
        series["map"] = preset
    option = {"animation": False, "series": [series]}
    empty = _layout(chart, option)
    assert not empty._polys
    assert empty.hit_test(_BOUNDS.center()) is None
    regions = {"A": _SQUARE, "incomplete": [[0, 0], [1, 1]]}
    populated = _layout(chart, {**option, "geo": {"regions": regions}})
    assert [name for name, _ in populated._polys] == ["A"]
    hit = populated.hit_test(_BOUNDS.center())
    assert hit["name"] == "A" and hit["value"] == 12
    cleared = _layout(chart, {**option, "geo": {"regions": {}}})
    assert not cleared._polys
    assert cleared.hit_test(_BOUNDS.center()) is None


def test_start_is_resolved_for_each_canvas(qtbot):
    """同名内置定义按窗口语言和局部译文创建节点，切换语言时不复用旧规格。"""
    registry = NodeRegistry.instance()
    current = locale_for(None)
    canvas = BlueprintCanvas(BlueprintGraph())
    qtbot.addWidget(canvas)
    try:
        set_language("zh")
        start = registry.spec("start")
        assert start.title == translation_catalog("zh")["blueprint.start"]
        assert registry.spec("start") is not start
        set_language("en", root=canvas)
        node = canvas.add_node_at("start", QPointF())
        assert node.title == translation_catalog("en")["blueprint.start"]
        set_translations({"blueprint.start": "Local"}, root=canvas)
        assert canvas.add_node_at("start", QPointF()).title == "Local"
        assert registry.spec("start") == start
        set_language("en")
        assert registry.spec("start").title == node.title
        assert start.title != node.title
    finally:
        set_translations(None, root=canvas)
        set_language(None, root=canvas)
        set_language(current)


def test_custom_start_preserves_its_owner_and_identity():
    """插件自注册的同名规格保持自身身份，注销后重新解析全局内置节点。"""
    registry = NodeRegistry.instance()
    original = registry.spec("start")
    custom = NodeSpec("start", "Private", "Test")
    registry.register(custom, owner=_OWNER)
    try:
        assert registry.spec("start", owner=_OWNER) is custom
        assert registry.create("start", owner=_OWNER).title == custom.title
        assert registry.spec("start") == original
    finally:
        registry.clear_owner(_OWNER)
    inherited = registry.spec("start", owner=_OWNER)
    assert inherited == original
    assert inherited is not original
