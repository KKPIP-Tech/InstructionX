"""用量面板容器共用的主题样式。"""

from InstructionX_UIKit import T


def surface_qss(selector: str) -> str:
    """按当前 UIKit 令牌生成指定 Qt 类名或对象选择器的底色、边框和圆角。"""
    return (
        f"{selector} {{ background-color: {T('color.bg.elevated')};"
        f" border: 1px solid {T('color.border')};"
        f" border-radius: {T('radius.md')}px; }}"
    )
