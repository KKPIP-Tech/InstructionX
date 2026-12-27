"""下游 alpha-v1.0.4 插件过渡层，限定于已核对的 1.0.5 快照。

上游包保持原样。宿主仅恢复旧地图入口与内置节点身份，不放宽新版数据校验。
"""

from functools import wraps

from PySide6.QtCore import QObject

import InstructionX_UIKit
from InstructionX_UIKit.blueprint import NodeRegistry, NodeSpec
from InstructionX_UIKit.charts import components
from InstructionX_UIKit.i18n import locale_for


_TARGET = "alpha-v1.0.5"
_LEGACY_MAP_NAMES = frozenset(("", "demo", "china-simple"))

# 保留下游 87b2380 已发布的公开常量，坐标仅为示意，不表示行政区划。
DEMO_MAP = {
    "华北": [(30, 18), (48, 14), (55, 24), (50, 34), (36, 32)],
    "东北": [(56, 4), (74, 6), (78, 20), (62, 26), (55, 18)],
    "华东": [(52, 36), (66, 34), (70, 48), (56, 52), (50, 44)],
    "华南": [(46, 56), (62, 54), (66, 68), (50, 72), (42, 64)],
    "华中": [(36, 36), (50, 36), (48, 52), (34, 50)],
    "西南": [(16, 40), (34, 38), (32, 58), (14, 60), (10, 48)],
    "西北": [(4, 10), (28, 12), (34, 34), (16, 38), (6, 28)],
}


def _install_map_compatibility() -> None:
    """恢复深层导入与旧预设别名，保持 Canvas 依赖的渲染器精确类型。"""
    if hasattr(components, "DEMO_MAP"):
        return
    original = components.MapSeriesRenderer._regions

    @wraps(original)
    def regions(renderer: components.MapSeriesRenderer) -> dict:
        option = getattr(renderer.chart, "_option", None) or {}
        preset = str(renderer.opt.get("map") or "")
        # 显式业务区域（含空集或无效数据）一律由新版处理，不得混入旧轮廓。
        if "geo" in option or "schema_version" in option or preset not in _LEGACY_MAP_NAMES:
            return original(renderer)
        return {name: list(points) for name, points in DEMO_MAP.items()}

    components.DEMO_MAP = DEMO_MAP
    components.__all__.append("DEMO_MAP")
    components.MapSeriesRenderer._regions = regions


class _LocalizedStart:
    """为共享注册表保留最近一份全局内置规格，不缓存窗口、插件定义或局部翻译。"""

    def __init__(self) -> None:
        self._key: tuple | None = None
        self._current: NodeSpec | None = None

    def __call__(self, spec: NodeSpec | None, context: QObject | None = None) -> NodeSpec | None:
        """按原始定义、地区及实际翻译识别变化，用户注册项由上游原样返回。"""
        localized = NodeRegistry._localized(spec, context)
        if context is not None or localized is spec:
            return localized
        key = (
            id(spec), locale_for(None).name(), localized.title,
            localized.category, localized.description,
            tuple(pin["name"] for pin in localized.outputs),
        )
        if key != self._key:
            self._key = key
            # 上游 replace 的 inputs 为浅拷贝，不允许旧插件改到其他作用域的模板。
            localized.inputs = [dict(pin) for pin in localized.inputs]
            self._current = localized
        return self._current


def install() -> None:
    """仅在宿主启动时安装一次。换上游版本后须重新核对适配点。"""
    if InstructionX_UIKit.__version__ != _TARGET:
        raise RuntimeError(f"UIKit 兼容层要求 {_TARGET}，请检查内置组件包版本")
    _install_map_compatibility()
    registry = NodeRegistry.instance()
    if not isinstance(registry._localized, _LocalizedStart):
        registry._localized = _LocalizedStart()
