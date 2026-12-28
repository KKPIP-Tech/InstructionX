"""只读获取 GNOME 和 Plasma 的快捷键，不申请桌面快捷键注册或监听权限。"""

import ast
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import monotonic


PLASMA_FILE = "kglobalshortcutsrc"
_MEDIA = "org.gnome.settings-daemon.plugins.media-keys"
_GNOME_SCHEMAS = (
    "org.gnome.desktop.wm.keybindings", "org.gnome.shell.keybindings",
    "org.gnome.mutter.keybindings", _MEDIA,
)
_CUSTOM_LIST = "custom-keybindings"
_CUSTOM_PATH = re.compile(r"/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/[\w-]+/")
_MODIFIER = re.compile(r"<([^>]+)>")
_MODIFIERS = {
    "primary": "Ctrl", "control": "Ctrl", "ctrl": "Ctrl", "shift": "Shift",
    "alt": "Alt", "mod1": "Alt", "super": "Meta", "meta": "Meta", "mod4": "Meta",
}
_KEY_NAMES = {
    "comma": ",", "period": ".", "plus": "+", "minus": "-", "equal": "=", "slash": "/",
    "backslash": "\\", "grave": "\x60", "bracketleft": "[", "bracketright": "]",
    "semicolon": ";", "apostrophe": "'", "space": "Space", "escape": "Esc", "delete": "Del",
}
_FIELD = re.compile(r"^((?:\\.|[^,\\])*),(?:\\.|[^,\\])*,")
_NONE = "none"
_MAX_SIZE = 512 * 1024
_MAX_VALUE = 4096
_MAX_CUSTOM = 64
_BUDGET_SECONDS = 1.5
_GSETTINGS = (Path("/usr/bin/gsettings"), Path("/bin/gsettings"))

type Query = Callable[[tuple[str, ...], float], str]


@dataclass(frozen=True, slots=True)
class Snapshot:
    """只包含可转换的按键声明，不携带命令、应用名或其他桌面配置。"""

    bindings: frozenset[str] = frozenset()
    complete: bool = False


def desktops(value: str) -> set[str]:
    """识别 XDG_CURRENT_DESKTOP 的多值会话。未识别的合成器只使用公共保护规则。"""
    return set(value.upper().split(":")) & {"GNOME", "KDE", "PLASMA"}


def plasma(config: Path) -> Snapshot:
    """读取 KGlobalAccel 当前值。忽略默认值和描述，保留制表符分隔的备选序列。"""
    file = config / PLASMA_FILE
    try:
        if not file.is_file():
            return Snapshot()
        with file.open("rb") as stream:
            raw = stream.read(_MAX_SIZE + 1)
        if len(raw) > _MAX_SIZE:
            return Snapshot()
        lines = raw.decode("utf-8").splitlines()
    except (OSError, UnicodeError):
        return Snapshot()
    values: set[str] = set()
    for line in lines:
        if line.startswith(("[", "#", "_k_")) or "=" not in line:
            continue
        match = _FIELD.match(line.partition("=")[-1])
        if not match:
            continue
        current = match.group(1).replace(r"\,", ",").replace(r"\t", "\t")
        values.update(key for key in current.split("\t") if key and key.lower() != _NONE)
    return Snapshot(frozenset(values), True)


def _accelerator(value: str) -> str:
    """将常见 GTK 加速键修饰符转成 Qt 可移植写法。未知修饰符整条略过。"""
    mods = [_MODIFIERS.get(name.lower()) for name in _MODIFIER.findall(value)]
    name = _MODIFIER.sub("", value)
    if not name or None in mods or name.lower() == "disabled":
        return ""
    return "+".join([*mods, _KEY_NAMES.get(name.lower(), name)])


def _values(text: str) -> tuple[str, ...]:
    if not text or len(text) > _MAX_VALUE or text.startswith("@as"):
        return ()
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError, RecursionError):
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(item for item in value if isinstance(item, str)) if isinstance(value, list) else ()


def _read(args: tuple[str, ...], timeout: float) -> str:
    executable = next((path for path in _GSETTINGS if path.is_file()), None)
    if executable is None:
        raise FileNotFoundError("缺少 GSettings")
    result = subprocess.run(
        [str(executable), *args], timeout=timeout, check=True, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    if len(result.stdout) > _MAX_SIZE:
        raise ValueError("桌面按键快照过大")
    return result.stdout.decode("utf-8").strip()


def _read_schema(schema: str, output: str, keys: set[str], paths: list[str]) -> None:
    for line in output.splitlines():
        columns = line.split(None, 2)
        if len(columns) != 3:
            continue
        group, name, value = columns
        if group != schema:
            continue
        values = _values(value)
        if group == _MEDIA and name == _CUSTOM_LIST:
            paths.extend(path for path in values if _CUSTOM_PATH.fullmatch(path))
        else:
            keys.update(values)


def gnome(query: Query = _read) -> Snapshot:
    """限时查询已知按键 schema 和自定义项的 binding 字段。不会查询用户定义的命令。"""
    end = monotonic() + _BUDGET_SECONDS
    keys, paths = set(), []
    complete = True
    for schema in _GNOME_SCHEMAS:
        if monotonic() >= end:
            return Snapshot(frozenset(filter(None, map(_accelerator, keys))))
        try:
            output = query(("list-recursively", schema), end - monotonic())
            _read_schema(schema, output, keys, paths)
        except (OSError, subprocess.SubprocessError, ValueError):
            complete = False
    for path in paths[:_MAX_CUSTOM]:
        if monotonic() >= end:
            complete = False
            break
        try:
            args = ("get", f"{_MEDIA}.custom-keybinding:{path}", "binding")
            keys.update(_values(query(args, end - monotonic())))
        except (OSError, subprocess.SubprocessError, ValueError):
            complete = False
    return Snapshot(frozenset(filter(None, map(_accelerator, keys))), complete and len(paths) <= _MAX_CUSTOM)


def discover(desktop: str, config: Path) -> Snapshot:
    """后台读取支持的桌面。若部分读取失败，已知的占用仍须避让。"""
    names = desktops(desktop)
    results = []
    if "GNOME" in names:
        results.append(gnome())
    if names & {"KDE", "PLASMA"}:
        results.append(plasma(config))
    bindings = frozenset(key for snapshot in results for key in snapshot.bindings)
    return Snapshot(bindings, bool(results) and all(snapshot.complete for snapshot in results))
