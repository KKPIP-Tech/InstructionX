"""主窗口显示选项，菜单和快捷键共用同一个动作。"""

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMainWindow, QMenu

from core.i18n import tr


class WindowDisplayActions(QObject):
    """管理当前窗口的显示开关。面板显隐与用户保存的宽松或紧凑模式互相独立。"""

    def __init__(self, window: QMainWindow) -> None:
        super().__init__(window)
        self._window = window
        self.skills_visible = self._toggle_action(Qt.Key.Key_F12, checked=True)

    def _toggle_action(self, key: Qt.Key, *, checked: bool) -> QAction:
        """创建窗口级开关，长按功能键只触发一次，子对话框不接管主窗口快捷键。"""
        action = QAction(self)
        action.setCheckable(True)
        action.setChecked(checked)
        action.setShortcut(QKeySequence(key))
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.setAutoRepeat(False)
        self._window.addAction(action)
        return action

    def add_to_menu(self, menu: QMenu) -> None:
        """将显示开关作为独立的一组加入编辑菜单。"""
        menu.addSeparator()
        menu.addAction(self.skills_visible)

    def retranslate_ui(self) -> None:
        """切换菜单语言，保留勾选状态和快捷键绑定。"""
        self.skills_visible.setText(tr("main_window", "menu.edit.show_skills_panel"))
