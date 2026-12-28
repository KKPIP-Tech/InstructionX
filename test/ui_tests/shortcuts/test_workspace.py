"""T02–09 当前挂载、缓存、过期菜单和旧插件的局部保存。"""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from core.commands.builtins import SAVE
from ui.work_area.load_error import PluginLoadError


def test_only_current_root_and_selected_document(desktop, qtbot):
    """T02、T03 导航按钮焦点不改变 B 的文档选择，菜单与键盘各触发一次。"""
    h = desktop
    h.open(h.a)
    h.press()
    h.open(h.b)
    h.press()
    h.b.current = 1
    navigation = QPushButton("导航", h.window.skills_panel)
    navigation.show()
    navigation.setFocus()
    qtbot.waitUntil(navigation.hasFocus)
    h.press()
    assert h.a.writes == [(0, 7)]
    assert h.b.writes == [(0, 7), (1, 4)]
    h.service.menu.save.trigger()
    assert h.b.writes[-1] == (1, 4) and h.b.save.call_count == 3
    assert h.a.roots == h.b.roots == 1
    h.open(h.a)
    assert h.a.roots == 2
    h.open(h.b)
    assert h.b.roots == 1


def test_empty_readonly_error_retry_and_legacy_save(desktop, qtbot, mocker):
    """T04 只读和加载失败页都交还 Ctrl+S，重试成功后才激活。"""
    h = desktop
    assert not h.service.menu.save.isEnabled() and not h.service.menu.save.shortcuts()
    h.open(h.c)
    local = QShortcut(QKeySequence.StandardKey.Save, h.c.page)
    local.setContext(Qt.ShortcutContext.WidgetShortcut)
    handler = mocker.Mock()
    local.activated.connect(handler)
    h.press()
    handler.assert_called_once()
    h.a.fail = True
    h.window._on_skill_clicked(h.a)
    error = h.window.work_area.work_layout.itemAt(0).widget()
    assert isinstance(error, PluginLoadError) and not h.service.menu.save.shortcuts()
    h.a.fail = False
    error.linkActivated.emit("retry")
    h.a.page.setFocus()
    qtbot.waitUntil(h.a.page.hasFocus)
    h.press()
    assert h.a.save.call_count == 1 and not h.c.writes


@pytest.mark.parametrize("reentry", ["hide", "show"])
def test_only_last_successful_mount_can_publish(desktop, reentry):
    """T05 旧页隐藏或新页显示时切只读页，外层请求不得覆盖快照。"""
    h = desktop
    h.open(h.a)
    activate = lambda: h.window._on_skill_clicked(h.c)
    if reentry == "hide":
        h.a.page.on_hide = activate
    else:
        h.b.prepare = lambda page: setattr(page, "on_show", activate)
    h.window._on_skill_clicked(h.b)
    assert h.service.mount.current.owner == h.c.owner
    assert h.c.page.isVisible() and h.window._active_plugin is h.c
    assert not h.service.menu.save.isEnabled()
    h.service.menu.save.trigger()
    assert not h.a.writes and not h.b.writes


@pytest.mark.parametrize("event", ["destroy", "hide", "transfer", "clear", "unload", "group"])
def test_lost_pages_do_not_own_shortcuts(desktop, event, qtbot):
    """T06 失去根或刷新分组时解除键。保留的实例无需重新注册命令。"""
    h = desktop
    h.open(h.b)
    root = h.b.page
    other = QWidget()
    qtbot.addWidget(other)
    events = {
        "destroy": root.deleteLater,
        "hide": root.hide,
        "transfer": lambda: root.setParent(other),
        "clear": h.window.work_area.clear,
        "unload": lambda: h.service.registry.revoke("B", h.b),
        "group": h.window._on_plugins_changed,
    }
    events[event]()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not h.service.menu.save.isEnabled() and not h.service.menu.save.shortcuts()
    assert h.service.mount.current is None
    if event == "group":
        h.open(h.b)
        assert h.b.page is root and h.service.menu.save.isEnabled()
        assert len(h.service.registry.entries(h.b.owner)) == 1


def test_old_menu_selection_is_never_redirected(desktop):
    """T12 aboutToHide 先到，切 B 后旧菜单项也不能向新目标发出保存。"""
    h = desktop
    h.open(h.a)
    menu = h.window._menu_edit
    menu.aboutToShow.emit()
    stale = h.service.menu.save
    menu.aboutToHide.emit()
    h.window._on_skill_clicked(h.b)
    stale.triggered[bool].emit(False)
    assert not h.a.writes and not h.b.writes
    assert h.service.menu.save is not stale
    h.service.menu.save.trigger()
    assert h.b.writes == [(0, 7)]


def test_predicate_reentry_revalidates_target(desktop, qtbot):
    """谓词在按键发出后同步切页，既不调用旧处理器也不向新页误发。"""
    h = desktop
    h.open(h.a)
    h.a.predicate.side_effect = lambda: h.window._on_skill_clicked(h.b) is None
    h.press()
    assert not h.a.writes and not h.b.writes
    qtbot.waitUntil(lambda: h.service.menu.save.isEnabled() and h.service.mount.current.owner == h.b.owner)
    h.service.menu.save.trigger()
    assert h.b.writes == [(0, 7)]


def test_availability_changes_remove_and_restore_shortcut(desktop):
    """禁用与撤销都移除平台保存键，重新启用不重复装键。"""
    h = desktop
    h.open(h.a)
    h.a.predicate.return_value = False
    h.a.commands.invalidate()
    assert not h.service.menu.save.isEnabled() and not h.service.menu.save.shortcuts()
    h.a.predicate.return_value = True
    h.a.commands.invalidate()
    assert h.service.actions.actions[SAVE].shortcuts() == QKeySequence.keyBindings(QKeySequence.StandardKey.Save)
    h.a.handle.dispose()
    assert not h.service.menu.save.shortcuts()
