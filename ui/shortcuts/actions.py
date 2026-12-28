"""管理现有 QAction 的窗口级快捷键，单个动作只连接一次业务槽。"""

from collections.abc import Mapping

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMainWindow

from core.commands import builtins
from core.commands.bindings import Bindings, Command
from ui.shortcuts.codec import parse, to_qt


class WindowActions(QObject):
    """同一份 QAction 供菜单、工作区链接和按键使用。只向 Qt 安装单段键。"""

    registered = Signal(QAction)
    routes_changed = Signal()

    def __init__(self, window: QMainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.commands: dict[str, Command] = {}
        self.actions: dict[str, QAction] = {}
        self.installed: dict[str, Bindings] = {}
        self.routes: dict[str, Bindings] = {}
        self._reserved: frozenset[int] | None = frozenset()

    def attach(self, actions: Mapping[str, QAction]) -> None:
        """按稳定 ID 接入框架动作，重复或遗漏会在初始化时抛出 ValueError。"""
        if self.actions or actions.keys() != builtins.DEFAULTS.keys():
            raise ValueError("窗口动作重复或不完整")
        for command_id, action in actions.items():
            keys = tuple(map(parse, builtins.DEFAULTS[command_id]))
            self.commands[command_id] = Command(command_id, keys, fixed=command_id in builtins.FIXED)
            self.add(command_id, action)
        self.install({item.id: item.defaults for item in self.commands.values()})

    def add(self, command_id: str, action: QAction) -> None:
        """将一个动作注册到窗口，确保隐藏标题栏后仍响应，重复 ID 抛出 ValueError。"""
        if command_id in self.actions:
            raise ValueError("窗口命令已注册")
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.setAutoRepeat(False)
        self.window.addAction(action)
        self.actions[command_id] = action
        self.registered.emit(action)

    def install(self, bindings: Mapping[str, Bindings]) -> None:
        """根据完整生效表先撤旧后装新，避免转移过程中两个动作同时持有一个键。"""
        self._replace(bindings)

    def restore(self, bindings: Mapping[str, Bindings]) -> None:
        """在安装出错后从上一次成功快照恢复，重新读取 Qt 状态以修复部分写入。"""
        self._replace(bindings)

    def reserve(self, keys: frozenset[int] | None) -> None:
        """暂时让出占用的首段。None 表示全部让出，不修改已确认的配置。"""
        if keys != self._reserved:
            self._reserved = keys
            self._replace(self.installed)

    def _available(self, bindings: Mapping[str, Bindings]) -> dict[str, Bindings]:
        if self._reserved is None:
            return {}
        return {key: usable for key, values in bindings.items()
                if (usable := tuple(seq for seq in values if seq[0] not in self._reserved))}

    def _replace(self, bindings: Mapping[str, Bindings]) -> None:
        routes = self._available(bindings)
        changes = {}
        for command_id, action in self.actions.items():
            keys = [to_qt(seq) for seq in routes.get(command_id, ()) if len(seq) == 1]
            if action.shortcuts() != keys:
                changes[action] = keys
        for action in changes:
            action.setShortcuts([])
        for action, keys in changes.items():
            if keys:
                action.setShortcuts(keys)
        self.installed = dict(bindings)
        if routes != self.routes:
            self.routes = routes
            self.routes_changed.emit()
