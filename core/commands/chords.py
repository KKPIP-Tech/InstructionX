"""连续键的首段索引。输入为已完成作用域、冲突和局部控件避让的可执行键表。"""

from collections.abc import Mapping

from .bindings import Bindings


class ChordIndex:
    """共享同一首段的命令进入同一组，第二段查表不扫描插件、不访问存储。"""

    def __init__(self, active: Mapping[str, Bindings]) -> None:
        self.singles: set[int] = set()
        self.prefixes: dict[int, dict[int, str]] = {}
        for command_id, bindings in active.items():
            for key in bindings:
                if len(key) == 1:
                    self.singles.add(key[0])
                else:
                    first, second = key
                    self.prefixes.setdefault(first, {})[second] = command_id

    def managed(self, key: int) -> bool:
        """尚未续完时，其他受管单段键与另一个前缀都不能触发独立操作。"""
        return key in self.singles or key in self.prefixes
