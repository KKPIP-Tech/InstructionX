"""把当前平台和加载成功的插件声明整理为纯值目录。设置页不会持有插件实例。"""

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass

from PySide6.QtGui import QGuiApplication, QKeySequence

from core.commands.bindings import MAX_STEPS, Bindings, Command, Sequence, effective
from core.commands.builtins import SAVE
from core.commands.keymap import Keymap
from core.commands.policy import KeyboardPolicy, Problem
from core.commands.registry import CommandRegistry, Entry
from core.i18n.fallback import ERROR_TEXT
from core.interfaces import IPlugin
from ui.shortcuts.actions import WindowActions
from ui.shortcuts.codec import parse, portable
from utils.logging_tools import LoggerManager, get_name


_STANDARD = QKeySequence.StandardKey
STANDARD_ACTIONS = {
    "undo": _STANDARD.Undo, "redo": _STANDARD.Redo, "copy": _STANDARD.Copy,
    "cut": _STANDARD.Cut, "paste": _STANDARD.Paste, "select_all": _STANDARD.SelectAll,
    "find": _STANDARD.Find, "next": _STANDARD.FindNext, "previous": _STANDARD.FindPrevious,
    "save_as": _STANDARD.SaveAs, "open": _STANDARD.Open, "new": _STANDARD.New, "close": _STANDARD.Close,
}


def platform_policy() -> KeyboardPolicy:
    """向平台请求惯用键的所有等价形式，保留桌面与实际 Qt 会话信息。"""
    standards = frozenset(key.toString(QKeySequence.PortableText)
                          for action in STANDARD_ACTIONS.values() for key in QKeySequence.keyBindings(action))
    save = frozenset(key.toString(QKeySequence.PortableText)
                     for key in QKeySequence.keyBindings(_STANDARD.Save))
    return KeyboardPolicy(sys.platform, os.getenv("XDG_CURRENT_DESKTOP", ""),
                          QGuiApplication.platformName(), standards=standards, save_keys=save)


@dataclass(frozen=True, slots=True)
class Caption:
    """目录只保留展示所需的标题和插件名。"""

    title: str
    plugin: str = ""


def _caption(plugin: IPlugin, entry: Entry, owner: str) -> Caption:
    """翻译失败时仍可用注册时声明的标题查找操作。"""
    name, title = owner, entry.title
    try:
        name = str(plugin.plugin_name or owner)
        facade = getattr(getattr(plugin, "_services", None), "localization", None)
        if entry.title_key and facade is not None:
            text = facade.tr(*entry.title_key)
            if isinstance(text, str) and text.strip() and text not in (entry.title_key[1], ERROR_TEXT):
                title = text
    except Exception as error:
        LoggerManager().warning(get_name(), f"插件命令 {entry.id} 标题回退，类型 {type(error).__name__}")
    return Caption(title.replace("\t", " "), name)


class Catalog:
    """仅在插件声明或语言变化时更新目录。解析失败的默认键不影响其他备选键和菜单。"""

    def __init__(self, actions: WindowActions, registry: CommandRegistry) -> None:
        self._actions = actions
        self._registry = registry
        self.policy = platform_policy()
        self.revision: int | None = None
        self.commands: dict[str, Command] = {}
        self.captions: dict[str, Caption] = {}
        self.malformed: set[str] = set()
        self.overrides: dict[str, Bindings] = {}
        self.keymap = self.plan(self.overrides)

    def sync(self, *, language: bool = False) -> bool:
        """按声明版本重建纯值快照，返回是否发生变化。运行时可用性不改变优先级。"""
        revision = self._registry.revision
        if self.revision == revision and not language:
            return False
        self.commands = self._actions.commands.copy()
        self.captions = {key: Caption(self._actions.caption(self._actions.actions[key])) for key in self.commands}
        self.malformed.clear()
        for owner, instance, entries in self._registry.published():
            for entry in entries:
                if entry.id != SAVE:
                    self._append(instance, entry, owner.plugin_id)
        self.revision = revision
        self.keymap = self.plan(self.overrides)
        return True

    def _append(self, plugin: IPlugin, entry: Entry, owner: str) -> None:
        values = []
        for text in entry.defaults:
            try:
                values.append(parse(text))
            except ValueError:
                self.malformed.add(entry.id)
        self.commands[entry.id] = Command(entry.id, effective(tuple(values), None), owner)
        self.captions[entry.id] = _caption(plugin, entry, owner)

    def check(self, command_id: str, key: Sequence) -> Problem | None:
        """按规范化段逐一检查平台占用、固定键及纯文本输入。"""
        try:
            if not 1 <= len(key) <= MAX_STEPS or parse(portable(key)) != key:
                return Problem.INVALID
        except (TypeError, OverflowError, ValueError):
            return Problem.INVALID
        return self.policy.reason(command_id, tuple(portable((step,)) for step in key))

    def configure(self, values: Mapping[str, Bindings]) -> None:
        """先重算完整生效表，成功后一次替换覆盖和键表。"""
        self.overrides, self.keymap = dict(values), self.plan(values)

    def plan(self, overrides: Mapping[str, Bindings]) -> Keymap:
        """解析给定覆盖的潜在交集，不改动实时生效表。"""
        return Keymap(self.commands.values(), overrides, self.check)
