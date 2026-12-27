"""主窗口显示选项，菜单和快捷键共用同一个动作。"""

from PySide6.QtCore import QMargins, QObject, Qt, Slot
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QLayout, QMainWindow, QMenu, QWidget

from core.i18n import tr


class WindowDisplayActions(QObject):
    """管理当前窗口的显示开关。面板显隐与用户保存的宽松或紧凑模式互相独立。"""

    def __init__(self, window: QMainWindow, title_bar: QWidget, layout: QLayout) -> None:
        super().__init__(window)
        self._window = window
        self._title_bar = title_bar
        self._layout = layout
        self._windowed_margins: QMargins | None = None
        self._restore_maximized = False
        self.full_screen = self._toggle_action(Qt.Key.Key_F11, checked=False)
        self.full_screen.triggered.connect(self._set_full_screen)
        self.skills_visible = self._toggle_action(Qt.Key.Key_F12, checked=True)

    def _toggle_action(self, key: Qt.Key, *, checked: bool) -> QAction:
        """创建窗口级开关，长按功能键只触发一次，子对话框不接管主窗口快捷键。"""
        action = QAction(self)
        action.setCheckable(True)
        action.setChecked(checked)
        action.setShortcut(QKeySequence(key))
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.setAutoRepeat(False)
        # 全屏会隐藏承载菜单的标题栏，快捷键仍须由可见的主窗口接收。
        self._window.addAction(action)
        return action

    def add_to_menu(self, menu: QMenu) -> None:
        """将显示开关作为独立的一组加入编辑菜单。"""
        menu.addSeparator()
        menu.addAction(self.full_screen)
        menu.addAction(self.skills_visible)

    def retranslate_ui(self) -> None:
        """切换菜单语言，保留勾选状态和快捷键绑定。"""
        self.full_screen.setText(tr("main_window", "menu.edit.full_screen"))
        self.skills_visible.setText(tr("main_window", "menu.edit.show_skills_panel"))

    @Slot(bool)
    def _set_full_screen(self, enabled: bool) -> None:
        """请求原生全屏，退出时让 Qt 恢复原来的普通窗口或最大化窗口。"""
        if enabled:
            self._window.showFullScreen()
        elif self._restore_maximized:
            self._window.showMaximized()
        else:
            self._window.showNormal()

    def sync_window_state(self, previous: Qt.WindowState) -> None:
        """依据 Qt 状态事件的旧标志同步标题栏与边距，兼容系统触发的全屏切换。"""
        full = self._window.isFullScreen()
        self.full_screen.setChecked(full)
        # Windows 快速从最大化切入全屏时，Qt 可能连续上报相同的旧状态。
        # 一次全屏只保存一次窗口布局，防止重复事件用零边距覆盖恢复值。
        margins = self._windowed_margins
        if full and margins is None:
            self._restore_maximized = bool(previous & Qt.WindowState.WindowMaximized)
            self._windowed_margins = self._layout.contentsMargins()
            self._title_bar.hide()
            self._layout.setContentsMargins(QMargins())
        elif not full and margins is not None:
            self._windowed_margins = None
            self._layout.setContentsMargins(margins)
            self._title_bar.show()
