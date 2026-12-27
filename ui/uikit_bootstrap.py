"""从当前项目加载唯一的 InstructionX_UIKit，并在插件导入前安装兼容行为。

入口和独立验证脚本应先导入本模块。保留 sys.path 末尾追加语义，
避免其他 ui 子包遮蔽第三方模块，发现错误来源时给出明确诊断。
"""

import sys
from importlib.util import find_spec
from pathlib import Path


_UI_DIR = Path(__file__).resolve().parent
_PACKAGE = "InstructionX_UIKit"
_EXPECTED = (_UI_DIR / _PACKAGE / "__init__.py").resolve()


def _check_origin() -> None:
    """阻止同名安装包、第二个项目副本或子包导入拆分全局单例。"""
    if str(_UI_DIR) not in sys.path:
        sys.path.append(str(_UI_DIR))
    duplicate = f"ui.{_PACKAGE}"
    if any(key == duplicate or key.startswith(duplicate + ".") for key in tuple(sys.modules)):
        raise ImportError(f"UIKit 已通过 {duplicate} 加载，请统一使用顶层包 {_PACKAGE}")
    spec = find_spec(_PACKAGE)
    origin = spec.origin if spec else None
    if not origin or Path(origin).resolve() != _EXPECTED:
        raise ImportError(f"UIKit 来源不匹配，期望 {_EXPECTED}，实际 {origin}。请检查 Python 导入路径。")


_check_origin()

# 先完成顶层包路径校验，避免兼容逻辑误作用于外部同名库。
from ui import uikit_compat  # noqa: E402

uikit_compat.install()
