"""设置页的纯值展示快照。不会为枚举命令创建插件 UI 或调用未挂载插件的谓词。"""

from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum

from PySide6.QtGui import QKeySequence

from core.commands.bindings import Bindings, Command, Sequence
from core.commands.builtins import SAVE
from core.commands.editor import BindingDraft
from core.commands.keymap import Keymap
from core.commands.policy import Problem
from core.i18n import tr
from ui.shortcuts.catalog import STANDARD_ACTIONS
from ui.shortcuts.codec import native, normalize, portable
from ui.shortcuts.service import ShortcutService


class Filter(StrEnum):
    """分类顺序与设置页选择器一致。"""

    ALL = "all"
    FRAMEWORK = "framework"
    CURRENT = "current"
    CHANGED = "changed"
    CONFLICT = "conflict"
    UNAVAILABLE = "unavailable"


def combinations(keys: Bindings) -> str:
    """将备选键和每条键中的顺次按键区别显示。"""
    return "  /  ".join(map(native, keys)) or tr("shortcuts", "unbound")


def reason(problem: Problem) -> str:
    """将规则层的拒绝原因转换为界面提示。"""
    return tr("shortcuts", f"problem.{problem.value}")


@dataclass(frozen=True, slots=True)
class Entry:
    """可复用的命令行信息，警告与实际生效的键分开，便于查找被拒绝的键。"""

    id: str
    title: str
    source: str
    requested: Bindings
    defaults: Bindings
    effective: Bindings
    filters: frozenset[Filter]
    fixed: bool = False
    missing: bool = False
    invalid: bool = False
    notes: tuple[str, ...] = ()

    def matches(self, group: Filter, text: str, key: Sequence | None) -> bool:
        """按范围、标题、插件、稳定 ID 和实按键过滤。首段也能找到以它开头的连续键。"""
        if group not in self.filters:
            return False
        if key and not any(binding[:len(key)] == key for binding in self.requested):
            return False
        names = (self.title, self.source, self.id, combinations(self.requested),
                 *(portable(value) for value in self.requested))
        return not text or text.strip().casefold() in " ".join(names).casefold()


def standards() -> list[Entry]:
    """列出本地控件保留的标准键，不向主窗口注册无处理器的动作。"""
    entries = []
    for name, value in STANDARD_ACTIONS.items():
        keys = tuple(dict.fromkeys(map(normalize, QKeySequence.keyBindings(value))))
        if keys:
            entries.append(Entry(f"standard.{name}", tr("shortcuts", f"standard.{name}"),
                                 tr("shortcuts", "local"), keys, keys, keys, frozenset([Filter.ALL]), fixed=True))
    return entries


class Entries:
    """计算各命令所属的场景和冲突提示，同一作用域只解析一次。"""

    def __init__(self, service: ShortcutService, draft: BindingDraft) -> None:
        self.service = service
        self.draft = draft
        self.plan = draft.plan()
        mount = service.mount.current
        self.current = mount.owner.plugin_id if mount else None
        self._scenes: dict[str | None, dict[str, Bindings]] = {}
        self._problems: dict[str, list[str]] = defaultdict(list)
        self._collect(self.plan)
        self._modified = draft.changes | draft.overrides.keys() | draft.invalid

    def _collect(self, plan: Keymap) -> None:
        """冲突的双方都列出对方、具体键及交集范围。"""
        for (key, binding), problem in plan.rejected.items():
            self._problems[key].append(f"{native(binding)} · {reason(problem)}")
        for pair in plan.collisions:
            for candidate, other in ((pair.left, pair.right), (pair.right, pair.left)):
                scope = self._scope(pair.owner)
                name = self.service.catalog.captions[other.id].title
                status = "suspended" if candidate in pair.suspended() else "priority"
                self._problems[candidate.id].append(tr("shortcuts", status, key=native(candidate.key),
                                                       scope=scope, other=name))

    def _scope(self, owner: str | None) -> str:
        if owner is None:
            return tr("shortcuts", "global")
        for command in self.draft.commands.values():
            if command.owner == owner:
                return self.service.catalog.captions[command.id].plugin
        return owner

    def _unavailable(self, command: Command) -> str:
        if command.owner is not None and command.owner != self.current:
            return tr("shortcuts", "inactive")
        action = self.service.actions.actions.get(command.id)
        if action is None or not action.isEnabled():
            if action and action.statusTip():
                return action.statusTip()
            return tr("shortcuts", "no_save" if command.id == SAVE else "disabled")
        return ""

    def _entry(self, command: Command) -> Entry:
        key = command.id
        info = self.service.catalog.captions[key]
        scope = command.owner or self.current
        if scope not in self._scenes:
            self._scenes[scope] = self.plan.scene(scope)
        keys = self._scenes[scope].get(key, ())
        usable = tuple(seq for seq in keys if seq[0] not in self.service.focus.ambiguous)
        source = tr("shortcuts", "plugin", name=info.plugin) if command.owner else self._scope(None)
        filters = {Filter.ALL}
        if not command.owner:
            filters.add(Filter.FRAMEWORK)
        elif command.owner == self.current:
            filters.add(Filter.CURRENT)
        if key in self._modified:
            filters.add(Filter.CHANGED)
        notes = list(self._problems[key])
        if usable != keys and scope == self.current:
            notes.append(tr("shortcuts", "ambiguous"))
            keys = usable
        if key in self.draft.invalid:
            notes.append(tr("shortcuts", "quarantined"))
        if key in self.service.catalog.malformed:
            notes.append(tr("shortcuts", "bad_default"))
        if notes:
            filters.add(Filter.CONFLICT)
        unavailable = self._unavailable(command)
        if unavailable or not keys:
            filters.add(Filter.UNAVAILABLE)
        if unavailable:
            notes.append(unavailable)
        title = info.title if command.owner else info.title.removesuffix("...").removesuffix("…")
        return Entry(key, title, source, self.plan.requested[key], command.defaults, keys,
                     frozenset(filters), command.fixed, invalid=key in self.draft.invalid, notes=tuple(notes))

    def all(self) -> list[Entry]:
        """合并现存命令、可清理的遗留记录与只读的平台标准键。"""
        entries = [self._entry(command) for command in self.draft.commands.values()]
        missing = (self.draft.overrides.keys() | self.draft.invalid) - self.draft.commands.keys()
        for key in sorted(missing):
            filters = {Filter.ALL, Filter.CHANGED, Filter.UNAVAILABLE}
            if key in self.draft.invalid:
                filters.add(Filter.CONFLICT)
            entries.append(Entry(key, key, tr("shortcuts", "missing"), self.draft.requested(key),
                                 (), (), frozenset(filters), missing=True, invalid=key in self.draft.invalid))
        # 将来版本可能保存与本地说明同名的 ID，只展示一次并保留清理入口。
        return entries + [entry for entry in standards() if entry.id not in missing]
