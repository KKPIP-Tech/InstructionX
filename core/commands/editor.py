"""快捷键设置草稿。转移按键时预览全部交集，确认后才同时更新双方。"""

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass

from .bindings import Bindings, Command, Relation, Sequence, compare, effective
from .builtins import FIXED
from .keymap import Check, Collision, Keymap
from .policy import Problem
from .preferences import DEFAULT_WAIT_MS, OVERRIDES, WAIT_KEY, WAIT_OPTIONS, Document


class EditError(ValueError):
    """编辑被拒绝的可翻译原因，不包含用户实际输入。"""

    def __init__(self, reason: Problem) -> None:
        self.reason = reason
        super().__init__(reason.value)


@dataclass(frozen=True, slots=True)
class Change:
    """一次预览中的一个命令，before 与 after 均为该命令全部备选键。"""

    id: str
    before: Bindings
    after: Bindings


@dataclass(frozen=True, slots=True)
class Proposal:
    """不可变的转移预览。版本变化后不得把旧确认直接应用于新目录。"""

    revision: int
    changes: tuple[Change, ...]

    @property
    def transfer(self) -> bool:
        """返回是否影响请求命令以外的其他操作。"""
        return len(self.changes) > 1


class BindingDraft:
    """只保存用户修改，不保存回调。重新装载目录时保留编辑，并让旧的预览过期。"""

    def __init__(self, document: Document, commands: Mapping[str, Command], check: Check,
                 catalog_revision: int | None = None) -> None:
        self.base = document
        self.catalog_revision = catalog_revision
        self.overrides = document.values.copy()
        self.commands = dict(commands)
        self._check = check
        self._cleared: set[str] = set()
        self._revision = 0
        self.wait_ms = document.wait_ms
        self._reset_wait = False

    @property
    def changes(self) -> set[str]:
        """返回和磁盘不同的命令 ID，区分继承、显式解绑及清除损坏项。"""
        keys = self.base.values.keys() | self.overrides.keys()
        return {k for k in keys if self.base.values.get(k) != self.overrides.get(k)} | self._cleared

    @property
    def dirty(self) -> bool:
        """用于切页、关闭和应用按钮的单一草稿判定。"""
        return bool(self.changes) or self.wait_ms != self.base.wait_ms or self._reset_wait

    @property
    def invalid(self) -> frozenset[str]:
        """返回尚未修复、尚未明确删除的隔离项。"""
        return self.base.invalid.difference(self._cleared, self.overrides)

    def rebase(self, commands: Mapping[str, Command], revision: int | None = None) -> None:
        """更新目录但不丢弃编辑，已卸载的操作可以单独清除。"""
        self.commands = dict(commands)
        self.catalog_revision = revision
        self._revision += 1

    def plan(self) -> Keymap:
        """返回当前草稿在全部潜在作用域中的冲突与占用。"""
        return Keymap(self.commands.values(), self.overrides, self._check)

    def requested(self, key: str) -> Bindings:
        """返回指定命令的有序键列表。缺失的插件只显示其已保存覆盖。"""
        command = self.commands.get(key)
        return effective(command.defaults if command else (), self.overrides.get(key))

    def _editable(self, command_id: str) -> Command:
        command = self.commands.get(command_id)
        if self.base.issue or command_id in FIXED or command and command.fixed:
            raise EditError(Problem.FIXED)
        if command is None:
            raise EditError(Problem.MISSING)
        return command

    def preview(self, command_id: str, key: Sequence, previous: Sequence | None = None) -> Proposal:
        """预览新增或替换一项。冲突、保留键或过期输入均抛出 EditError。"""
        command = self._editable(command_id)
        reason = self._check(command_id, key)
        if reason:
            raise EditError(reason)
        old = self.requested(command_id)
        if previous is not None and previous not in old:
            raise EditError(Problem.STALE)
        if key in old and key != previous:
            raise EditError(Problem.DUPLICATE)
        new = (*old, key) if previous is None else tuple(key if x == previous else x for x in old)
        changes = [Change(command_id, old, new)]
        for other in self.commands.values():
            conflict = self._remove_conflicts(command, key, previous, other)
            if conflict:
                changes.append(conflict)
        return Proposal(self._revision, tuple(changes))

    def _remove_conflicts(self, target: Command, key: Sequence, previous: Sequence | None,
                          other: Command) -> Change | None:
        """按可能生效的交集查找完整键和前缀，禁用或忙碌不能让冲突消失。"""
        old = self.requested(other.id)
        removed = {seq for seq in old if compare(key, seq, target.owner, other.owner)
                   in (Relation.PREFIX, Relation.EXACT)}
        if other.id == target.id:
            removed.discard(previous)
            if removed:
                raise EditError(Problem.OVERLAP)
            return None
        if not removed:
            return None
        self._editable(other.id)
        return Change(other.id, old, tuple(seq for seq in old if seq not in removed))

    def accept(self, proposal: Proposal) -> None:
        """仅接收当前预览。一次替换全部相关列表，失败不留下半份转移。"""
        if self._revision != proposal.revision:
            raise EditError(Problem.STALE)
        for change in proposal.changes:
            self._editable(change.id)
            if self.requested(change.id) != change.before:
                raise EditError(Problem.STALE)
        if proposal.transfer or any(change.before != change.after for change in proposal.changes):
            self.overrides.update({change.id: change.after for change in proposal.changes})
        self._revision += 1

    def remove(self, command_id: str, key: Sequence | None = None) -> None:
        """移除选定备选键或明确解除全部绑定。固定或过期项抛出 EditError。"""
        self._editable(command_id)
        current = self.requested(command_id)
        if key is not None and key not in current:
            raise EditError(Problem.STALE)
        self.overrides[command_id] = () if key is None else tuple(seq for seq in current if seq != key)
        self._revision += 1

    def reset(self, command_id: str) -> None:
        """恢复默认或显式清除某个失效记录。固定项的真实绑定不可改变。"""
        if self.base.issue or command_id in FIXED and command_id not in self.base.invalid:
            raise EditError(Problem.FIXED)
        self.overrides.pop(command_id, None)
        if command_id in self.base.invalid:
            self._cleared.add(command_id)
        self._revision += 1

    def reset_all(self) -> None:
        """恢复已知操作与等待时间。保留用户暂时卸载的插件设置。"""
        if self.base.issue:
            raise EditError(Problem.FIXED)
        for key in self.commands.keys() & (self.overrides.keys() | self.base.invalid):
            self.reset(key)
        self.wait_ms = DEFAULT_WAIT_MS
        self._reset_wait = self.base.invalid_wait

    def validate(self) -> None:
        """重新验证改动，旧配置中未触碰的失效或冲突不阻断其他设置。"""
        if self.base.issue or type(self.wait_ms) is not int or self.wait_ms not in WAIT_OPTIONS:
            raise EditError(Problem.INVALID)
        touched = self.changes & self.overrides.keys()
        plan = self.plan()
        for key in touched:
            self._editable(key)
        for (key, _), problem in plan.rejected.items():
            if key in touched:
                raise EditError(problem)
        if any(self._changed_collision(pair, touched) for pair in plan.collisions):
            raise EditError(Problem.OVERLAP)

    def _changed_collision(self, pair: Collision, touched: set[str]) -> bool:
        """恢复默认会移除覆盖，也可能把刚转给其他命令的键重新带回。"""
        if pair.left.id in touched or pair.right.id in touched:
            return True
        for restored, other in ((pair.left, pair.right), (pair.right, pair.left)):
            if restored.id in self.overrides or other.id not in self.overrides:
                continue
            previous = self.base.values.get(restored.id)
            if previous is not None and restored.key not in previous:
                return True
        # 允许恢复全部默认，开发者原有的冲突仍由运行时按作用域裁决。
        return False

    def encode(self, portable: Callable[[Sequence], str]) -> dict:
        """生成单次写入的完整对象。未知版本只读，未编辑的原始条目保持原样。"""
        self.validate()
        data = deepcopy(self.base.raw)
        values = data[OVERRIDES]
        for key in sorted(self.changes):
            if key in self.overrides:
                values[key] = [portable(seq) for seq in self.overrides[key]]
            else:
                values.pop(key, None)
        if self.wait_ms != self.base.wait_ms or self._reset_wait:
            if self.wait_ms == DEFAULT_WAIT_MS:
                data.pop(WAIT_KEY, None)
            else:
                data[WAIT_KEY] = self.wait_ms
        return data
