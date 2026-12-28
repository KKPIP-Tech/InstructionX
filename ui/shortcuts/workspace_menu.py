"""以不可变目标绑定菜单项。切页后旧菜单触发信号不能被重定向到另一插件。"""

from collections.abc import Mapping

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMenu

from core.commands.builtins import SAVE
from core.commands.bindings import Command
from core.commands.runner import Refusal, Target
from core.i18n import tr
from ui.shortcuts.actions import WindowActions
from ui.shortcuts.catalog import Caption
from ui.shortcuts.codec import normalize


class WorkspaceMenu(QObject):
    """编辑菜单首组随活动目标替换。菜单、键盘使用同一个执行入口。"""

    requested = Signal(object)

    def __init__(self, menu: QMenu, actions: WindowActions) -> None:
        super().__init__(menu)
        self._actions = actions
        self._menu = menu
        self._anchor = menu.insertSeparator(menu.actions()[0])
        self._targets: dict[QAction, Target] = {}
        self.operations = QMenu(menu)
        self._custom: dict[str, QAction] = {}
        keys = QKeySequence.keyBindings(QKeySequence.StandardKey.Save)
        actions.commands[SAVE] = Command(SAVE, tuple(dict.fromkeys(map(normalize, keys))), fixed=True)
        self.save = self._new_action(SAVE, None)
        self.save.setEnabled(False)
        self.retranslate()

    def _new_action(self, command_id: str, target: Target | None) -> QAction:
        action = QAction(self)
        if target is not None:
            self._targets[action] = target
            action.triggered.connect(self._triggered)
        self._actions.add(command_id, action)
        if command_id == SAVE:
            before = self.operations.menuAction() if self._custom else self._anchor
            self._menu.insertAction(before, action)
        else:
            self.operations.addAction(action)
        return action

    @Slot()
    def _triggered(self) -> None:
        # aboutToHide 可能先于 triggered。只接受已展示的那个 QAction 的绑定。
        target = self._targets.get(self.sender())
        if target is not None:
            self.requested.emit(target)

    def _retire(self, command_id: str) -> None:
        action = self._actions.actions.pop(command_id)
        self._targets.pop(action, None)
        action.setEnabled(False)
        action.setShortcuts([])
        (self._menu if command_id == SAVE else self.operations).removeAction(action)
        self._actions.window.removeAction(action)
        action.deleteLater()

    def update_save(self, target: Target | None, refusal: Refusal | None) -> None:
        """绑定到一次挂载，忙碌或谓词禁用时保留可见的菜单说明。"""
        if target != self._targets.get(self.save):
            self._retire(SAVE)
            self.save = self._new_action(SAVE, target)
        self.save.setEnabled(target is not None and refusal is None)
        self.save.setStatusTip(tr("shortcuts", "busy") if refusal == Refusal.BUSY else "")
        self.retranslate()

    def update_operations(self, states: Mapping[str, tuple[Target, Refusal | None]],
                          captions: Mapping[str, Caption]) -> None:
        """按稳定命令和不可变目标复用当前菜单，未绑定或相撞的操作仍可显式点击。"""
        for key, action in tuple(self._custom.items()):
            if key not in states or self._targets[action] != states[key][0]:
                self._retire(key)
                del self._custom[key]
        for key, (target, refusal) in states.items():
            if key not in self._custom:
                self._custom[key] = self._new_action(key, target)
            action = self._custom[key]
            action.setText(captions[key].title.replace("&", "&&"))
            action.setEnabled(refusal is None)
            action.setStatusTip(tr("shortcuts", "busy") if refusal == Refusal.BUSY else "")
        present = self.operations.menuAction() in self._menu.actions()
        if self._custom and not present:
            self._menu.insertMenu(self._anchor, self.operations)
        elif not self._custom and present:
            self._menu.removeAction(self.operations.menuAction())

    def retranslate(self) -> None:
        """仅刷新显示文案，不改注册与目标。"""
        self.save.setText(tr("shortcuts", "save"))
        self.operations.setTitle(tr("shortcuts", "operations"))
