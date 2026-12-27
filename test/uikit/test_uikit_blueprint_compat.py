"""从 alpha-v1.0.4 画布实际输出提取的合成样本，仅在内存中验证。"""

from copy import deepcopy

import pytest

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph


def _legacy():
    """旧文件仅含图、视图、引脚和业务属性，没有版本或分组字段。"""
    pin = {"id": "out", "name": "out", "direction": "output", "data_type": "exec", "multi": False}
    nodes = [
        {"id": "a", "type_name": "start", "title": "开始", "pos": [25, 35], "size": [160, 106],
         "accent": None, "inputs": [], "outputs": [pin], "properties": {"count": 12, "title": "旧版示例"}},
        {"id": "b", "type_name": "custom", "title": "结束", "pos": [280, 150], "size": [160, 60],
         "accent": None, "inputs": [dict(pin, id="in", name="in", direction="input")],
         "outputs": [], "properties": {}},
    ]
    edge = {"id": "edge1", "from_node": "a", "from_pin": "out", "to_node": "b", "to_pin": "in"}
    return {"graph": {"nodes": nodes, "edges": [edge]}, "view": {"zoom": 1.25, "offset": [-4, 18]}}


def test_legacy_graph_preserves_contents_and_grouped_copy(qtbot):
    """加载旧格式不修改输入，另存新格式后分组、边、视图、业务属性均可恢复。"""
    canvas = BlueprintCanvas(BlueprintGraph())
    qtbot.addWidget(canvas)
    source = _legacy()
    canvas.from_dict(source)
    assert canvas.graph.create_group(["a", "b"], "验证组", group_id="group1")
    saved = canvas.to_dict()
    assert saved["view"] == source["view"]
    new_graph = saved["graph"]
    assert new_graph["schema_version"] == 2 and len(new_graph["groups"]) == 1
    for key in ("nodes", "edges"):
        assert new_graph[key] == source["graph"][key]
    assert source == _legacy()
    canvas.from_dict(deepcopy(saved))
    assert canvas.to_dict() == saved
    # 旧写入器只保存 nodes 与 edges，两者相等不足以证明降级无损。
    assert {key: new_graph[key] for key in source["graph"]} != new_graph


@pytest.mark.parametrize("problem", ["missing", "future", "dangling", "duplicate", "zoom"])
def test_invalid_file_preserves_live_canvas(qtbot, problem):
    """拒绝无效数据时既不替换正在编辑的画布，也不改变原始输入。"""
    canvas = BlueprintCanvas(BlueprintGraph())
    qtbot.addWidget(canvas)
    canvas.from_dict(_legacy())
    before = canvas.to_dict()
    source = _legacy()
    graph = source["graph"]
    match problem:
        case "missing":
            graph.clear()
        case "future":
            graph["schema_version"] = 999
        case "dangling":
            graph["edges"][0]["to_node"] = "missing"
        case "duplicate":
            graph["nodes"][0]["outputs"] *= 2
        case "zoom":
            source["view"]["zoom"] = "NaN"
        case _:
            pytest.fail(f"未知损坏方式 {problem}")
    original = deepcopy(source)
    with pytest.raises(ValueError):
        canvas.from_dict(source)
    assert canvas.to_dict() == before
    assert source == original
