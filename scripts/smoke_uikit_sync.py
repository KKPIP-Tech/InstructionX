"""验证内置 UIKit 的来源、运行环境、资源和旧插件入口，支持离线和源码发行包。"""

import hashlib
import importlib
import sys
from importlib.metadata import version
from pathlib import Path

from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtCore import qVersion
from PySide6.QtGui import QFontDatabase, QShader
from PySide6.QtWidgets import QApplication

# 支持从任意工作目录直接运行本脚本。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import ui.uikit_bootstrap  # noqa: E402, F401
import InstructionX_UIKit  # noqa: E402
from InstructionX_UIKit.components import BudgetSliderGroup  # noqa: E402
from InstructionX_UIKit.icons import ICONOIR_NAMES, icon_svg  # noqa: E402
from ui.uikit_theme import apply_uikit_theme  # noqa: E402


KIT = PROJECT_ROOT / "ui" / "InstructionX_UIKit"
EXPECTED_VERSION = "alpha-v1.0.5"
QT_VERSION = "6.12.0"
SOURCE_REVISION = "3457853d3e956e1785d801160458093b146e72f6"
SOURCE_TREE = "fe8c74701cd819eb5eed38d60a30862567dbf1eb"
# 对 Git 原始文件逐一计算 SHA-256，再按相对路径排序汇总。无需 Git 或外部清单。
PACKAGE_DIGEST = "d01f991ccfce3bd5afa03e7369d08240232e0b493805b2c51ac182800a1ba3dd"
FONT_DIGEST = "58c074163327eef5e7f0ef628b7656d4cad64430d0eaa9699f278948a25a3758"
FILE_COUNT = 540
SHADER_COUNT = 38
FONT_COUNT = 13
BINARY_SUFFIXES = {".qsb", ".rcc"}
REQUIRED_MODULES = (
    "charts.canvas_factory", "charts.canvas_item_viewport", "charts.rhi_viewport",
    "blueprint.canvas_viewport", "code_editor.completion", "components.math_render",
    "desktop", "spatial", "medical", "data", "mermaid",
)
REQUIRED_ASSETS = (
    "components/_math_worker.py", "mermaid/mermaid.min.js", "resources/uikit.rcc",
    "charts/rhi_scene.qml", "blueprint/rhi_scene.qml",
)
REQUIRED_ICONS = ("home", "component", "stats-report", "view-grid", "play", "settings")
EXPECTED_ICONOIR_COUNT = 1671


def _require(condition: bool, message: str) -> None:
    """在优化模式下也执行检查，失败时给出具体原因。"""
    if not condition:
        raise AssertionError(message)


def _verify_snapshot() -> None:
    """核对 540 个发布文件及所有 QSB，忽略 Python 缓存和 macOS 访达缓存。"""
    paths = sorted(
        path.relative_to(KIT).as_posix() for path in KIT.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store"
    )
    _require(len(paths) == FILE_COUNT, f"组件包文件数不符，实际 {len(paths)}")
    checksum = hashlib.sha256()
    shaders = 0
    for name in paths:
        path = KIT / name
        data = path.read_bytes()
        if path.suffix not in BINARY_SUFFIXES:
            data = data.replace(b"\r\n", b"\n")
        if path.suffix == ".qsb":
            _require(QShader.fromSerialized(data).isValid(), f"无效着色器 {name}")
            shaders += 1
        digest = hashlib.sha256(data)
        if path.suffix == ".rcc":
            _require(digest.hexdigest() == FONT_DIGEST, f"字体资源损坏 {name}")
        checksum.update(name.encode("utf-8") + b"\0" + digest.digest())
    _require(shaders == SHADER_COUNT, f"着色器数量不符，实际 {shaders}")
    _require(checksum.hexdigest() == PACKAGE_DIGEST, f"组件包偏离上游子树 {SOURCE_TREE}")


def _verify_runtime() -> None:
    """核对 PySide6、Qt、Canvas Painter 和 WebEngine 绑定及实际运行库。"""
    for name in ("PySide6", "PySide6-Essentials", "PySide6-Addons", "shiboken6"):
        _require(version(name) == QT_VERSION, f"{name} 版本不符，实际 {version(name)}")
    _require(qVersion() == QT_VERSION, f"Qt 运行库版本不符，实际 {qVersion()}")
    _require(QCanvasPainterWidget is not None, "缺少 QCanvasPainterWidget")
    for name in ("QtWebEngineCore", "QtWebEngineWidgets", "QtPdf"):
        importlib.import_module(f"PySide6.{name}")


def check_library() -> None:
    """验证本项目包来源、模块和完整图标库，拒绝双重加载。"""
    _require(InstructionX_UIKit.__version__ == EXPECTED_VERSION, "UIKit 版本不匹配")
    _require(Path(InstructionX_UIKit.__file__).resolve().parent == KIT, "UIKit 路径不符")
    _require(BudgetSliderGroup is not None, "缺少 BudgetSliderGroup")
    for name in REQUIRED_MODULES:
        importlib.import_module(f"InstructionX_UIKit.{name}")
    for relative in REQUIRED_ASSETS:
        _require((KIT / relative).is_file(), f"缺少资源 {relative}")
    for name in tuple(sys.modules):
        _require(name.split(".")[:2] != ["ui", "InstructionX_UIKit"], f"重复加载 {name}")
    _require(len(set(ICONOIR_NAMES)) == EXPECTED_ICONOIR_COUNT, "Iconoir 图标数不符")
    for icon_name in REQUIRED_ICONS:
        _require("<svg" in icon_svg(icon_name), f"无效图标 {icon_name}")


def _verify_fonts(app: QApplication) -> None:
    """切换主题后验证实际注册的字体可读且没有重复加载。"""
    apply_uikit_theme(app, "light")
    loaded = dict(app._instructionx_misans_ids)
    _require(len(set(loaded.values())) == FONT_COUNT, "MiSans 资源注册不完整")
    for family, index in loaded.items():
        _require(family in QFontDatabase.applicationFontFamilies(index), f"字体未就绪 {family}")
    _require(app.font().family() == "MiSans VF", "应用未使用 MiSans VF")
    apply_uikit_theme(app, "dark")
    _require(loaded == app._instructionx_misans_ids, "换肤后字体注册发生变化")


def main() -> int:
    """执行同步检查。校验失败时抛出带有原因的异常并返回非零进程状态。"""
    _verify_runtime()
    _verify_snapshot()
    check_library()
    app = QApplication.instance() or QApplication([])
    _verify_fonts(app)
    print(f"UIKit 同步冒烟 PASS  {EXPECTED_VERSION}  {SOURCE_REVISION}  Qt {qVersion()}")
    print(f"文件 {FILE_COUNT}  QSB {SHADER_COUNT}  MiSans {FONT_COUNT}  Iconoir {EXPECTED_ICONOIR_COUNT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
