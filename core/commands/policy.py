"""主窗口的固定键和各平台系统键。输入为 Qt 规范化后的单段 PortableText。"""

from dataclasses import dataclass
from enum import StrEnum

from .builtins import FULL_SCREEN, SAVE, SKILLS_PANEL


class Problem(StrEnum):
    """用户录制、插件默认值和旧设置共用的拒绝原因。"""

    INVALID = "invalid"
    STANDARD = "standard"
    SYSTEM = "system"
    INPUT = "input"
    FIXED = "fixed"
    MISSING = "missing"
    OVERLAP = "overlap"
    STALE = "stale"
    DUPLICATE = "duplicate"


# 宿主不接管本地编辑行为。Ctrl 在 macOS 的 Qt 可移植文本中对应 Command。
_LOCKED = {"F11": FULL_SCREEN, "F12": SKILLS_PANEL, "Ctrl+S": SAVE}
_PROTECTED = frozenset((
    "Ctrl+Shift+S", "Ctrl+Z", "Ctrl+Y", "Ctrl+Shift+Z", "Ctrl+X", "Ctrl+V",
    "Ctrl+A", "Ctrl+N", "Ctrl+O", "Ctrl+W", "Ctrl+Ins", "Shift+Ins", "Shift+Del",
))
# 作为完整操作或首段时保护查找和复制。显式进入等待后允许用作连续键后缀。
_SUFFIX_ONLY = frozenset(("Ctrl+F", "Ctrl+C"))
_SHARED = frozenset((
    "Alt+Tab", "Alt+Shift+Tab", "Alt+Esc", "Alt+Shift+Esc", "Alt+Space", "Alt+F4",
    "Ctrl+Esc", "Ctrl+Shift+Esc", "Ctrl+Space", "Ctrl+Shift+Space", "Shift+Space",
))
_SYSTEM_KEYS = frozenset((
    "Print", "SysReq", "Pause", "CapsLock", "NumLock", "ScrollLock",
    "Power Off", "Power Down", "Standby", "Sleep", "Wake Up", "Menu",
))
_LINUX = frozenset((
    "Alt+`", "Alt+Shift+`", "Alt+F1", "Alt+F2", "Alt+F3", "Alt+F5", "Alt+F6",
    "Alt+F7", "Alt+F8", "Alt+F9", "Alt+F10", "Alt+F11", "Alt+F12",
    "Ctrl+Shift+F12", "Ctrl+Alt+L", "Ctrl+Alt+T", "Ctrl+Alt+Del",
    *(f"Ctrl+F{number}" for number in range(1, 13)),
))
_MAC = frozenset((
    "Ctrl+Tab", "Ctrl+Shift+Tab", "Ctrl+`", "Ctrl+Shift+`", "Ctrl+Q", "Ctrl+H",
    "Ctrl+M", "Ctrl+Shift+Q", "Ctrl+Alt+Esc", "Ctrl+Alt+Space", "Ctrl+Alt+D",
    "Ctrl+Alt+H", "Ctrl+Alt+M", "Ctrl+Alt+Shift+Q", "Ctrl+Shift+3", "Ctrl+Shift+4",
    "Ctrl+Shift+5", "Ctrl+Shift+6",
))
_WINDOWS = frozenset(("Alt+F8", "Alt+Shift+F10", "Ctrl+Alt+Del", "Ctrl+Shift+F10"))
_NAVIGATION = frozenset(("Esc", "Tab", "Backtab", "Return", "Enter", "Backspace", "Del", "Space"))


@dataclass(frozen=True, slots=True)
class KeyboardPolicy:
    """以平台和桌面快照判断已知占用。未知桌面沿用保守的 Linux 公共规则。"""

    platform: str
    desktop: str = ""
    session: str = ""
    occupied: frozenset[str] = frozenset()
    standards: frozenset[str] = frozenset()
    save_keys: frozenset[str] = frozenset()

    def reason(self, command_id: str, steps: tuple[str, ...]) -> Problem | None:
        """返回第一处不可分配的原因。系统占用优先，即使固定键也不抢占桌面。"""
        for index, text in enumerate(steps):
            if self._system(text):
                return Problem.SYSTEM
            if text in _LOCKED or text in self.save_keys:
                if len(steps) != 1 or command_id != _LOCKED.get(text, SAVE):
                    return Problem.FIXED
                continue
            if index and text in _SUFFIX_ONLY:
                continue
            if text in _PROTECTED or text in _SUFFIX_ONLY or text in self.standards:
                return Problem.STANDARD
            if self._typing(text):
                return Problem.INPUT
        return None

    def _system(self, text: str) -> bool:
        key = text.rsplit("+", 1)[-1]
        if text in _SHARED or text in self.occupied or key in _SYSTEM_KEYS or "Meta+" in text:
            return True
        if self.platform == "darwin":
            return text in _MAC
        # AltGr 在 Windows 和一些 XKB 布局上可能表现为 Ctrl+Alt。
        if "Ctrl+" in text and "Alt+" in text:
            return True
        return text in (_WINDOWS if self.platform == "win32" else _LINUX)

    def _typing(self, text: str) -> bool:
        key = text.rsplit("+", 1)[-1]
        if key in _NAVIGATION or text in ("F10", "Shift+F10"):
            return True
        if "Num+" in text and not key.isdecimal():
            return True
        if key.startswith("F") and key[1:].isdecimal():
            return False
        if self.platform == "darwin" and "Alt+" in text and "Ctrl+" not in text:
            return True
        return "Ctrl+" not in text and "Alt+" not in text
