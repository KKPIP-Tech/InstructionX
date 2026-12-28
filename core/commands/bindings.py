"""按键序列、备选键和潜在作用域。运行时是否可用不改变冲突关系。"""

from dataclasses import dataclass
from enum import StrEnum


type Sequence = tuple[int, ...]
type Bindings = tuple[Sequence, ...]
MAX_STEPS = 2


class Relation(StrEnum):
    """比较两条已规范化的完整序列，供运行时和设置预览共用。"""

    DISJOINT = "disjoint"
    EXACT = "exact"
    PREFIX = "prefix"
    DISTINCT = "distinct"


def compare(left: Sequence, right: Sequence,
            owner: str | None = None, other: str | None = None) -> Relation:
    """比较非空序列 left、right。owner、other 为插件安装 ID，None 表示整个窗口。"""
    if owner is not None and other is not None and owner != other:
        return Relation.DISJOINT
    if left == right:
        return Relation.EXACT
    length = min(len(left), len(right))
    if left[:length] == right[:length]:
        return Relation.PREFIX
    return Relation.DISTINCT


def effective(defaults: Bindings, override: Bindings | None) -> Bindings:
    """按声明顺序去重。仅 None 继承 defaults，空元组明确解除全部绑定。"""
    return tuple(dict.fromkeys(defaults if override is None else override))


@dataclass(frozen=True, slots=True)
class Command:
    """命令的稳定身份与默认键。插件作用域使用安装 ID，不依赖名称和实例代次。"""

    id: str
    defaults: Bindings = ()
    owner: str | None = None
    fixed: bool = False
