"""按潜在作用域检测冲突，在具体页面按优先级选择可用按键。"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import IntEnum

from .bindings import Bindings, Command, Relation, Sequence, compare, effective
from .policy import Problem


class Priority(IntEnum):
    """仅用于解决已有绑定。新编辑遇到冲突仍需用户明确处理。"""

    PLUGIN = 1
    FRAMEWORK = 2
    USER = 3
    FIXED = 4


@dataclass(frozen=True, slots=True)
class Candidate:
    """一条候选键，冲突不影响命令的其他备选键。"""

    id: str
    owner: str | None
    key: Sequence
    priority: Priority


@dataclass(frozen=True, slots=True)
class Collision:
    """记录潜在交集。owner 为 None 表示所有页面，否则只影响指定插件。"""

    left: Candidate
    right: Candidate
    relation: Relation

    @property
    def owner(self) -> str | None:
        """返回实际有冲突的插件作用域。"""
        return self.left.owner or self.right.owner

    def suspended(self) -> tuple[Candidate, ...]:
        """返回被压制的候选键。相同优先级必须对称停用。"""
        if self.left.priority == self.right.priority:
            return self.left, self.right
        return (min((self.left, self.right), key=lambda item: item.priority),)


type Check = Callable[[str, Sequence], Problem | None]


def priority(command: Command, customized: bool) -> Priority:
    """区分固定操作、完整用户覆盖、框架默认与插件默认。"""
    if command.fixed:
        return Priority.FIXED
    if customized:
        return Priority.USER
    return Priority.PLUGIN if command.owner is not None else Priority.FRAMEWORK


class Keymap:
    """一份不可依赖注册顺序、焦点或 busy 状态的解析结果。按首段索引潜在冲突。"""

    def __init__(self, commands: Iterable[Command], overrides: Mapping[str, Bindings], check: Check) -> None:
        self.requested: dict[str, Bindings] = {}
        self.rejected: dict[tuple[str, Sequence], Problem] = {}
        self.collisions: list[Collision] = []
        self.candidates: list[Candidate] = []
        self._index: dict[int, list[Candidate]] = defaultdict(list)
        for command in commands:
            custom = None if command.fixed else overrides.get(command.id)
            keys = effective(command.defaults, custom)
            self.requested[command.id] = keys
            for key in keys:
                self._add(command, key, priority(command, custom is not None), check)

    def _add(self, command: Command, key: Sequence, rank: Priority, check: Check) -> None:
        reason = check(command.id, key)
        if reason:
            self.rejected[command.id, key] = reason
            return
        candidate = Candidate(command.id, command.owner, key, rank)
        for previous in self._index[key[0]]:
            relation = compare(previous.key, key, previous.owner, command.owner)
            if relation in (Relation.EXACT, Relation.PREFIX):
                self.collisions.append(Collision(previous, candidate, relation))
        self._index[key[0]].append(candidate)
        self.candidates.append(candidate)

    def scene(self, owner: str | None) -> dict[str, Bindings]:
        """得到当前安装 ID 下的完整生效表，禁用处理器不能改变冲突裁决。"""
        blocked = {item for pair in self.collisions if pair.owner is None or pair.owner == owner
                   for item in pair.suspended()}
        result: dict[str, list[Sequence]] = defaultdict(list)
        for item in self.candidates:
            if item not in blocked and (item.owner is None or item.owner == owner):
                result[item.id].append(item.key)
        return {key: tuple(values) for key, values in result.items()}
