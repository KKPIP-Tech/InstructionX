"""T22 无可用按键时从鼠标和触屏退出广告机布局。"""

from dataclasses import replace

import pytest
from PySide6.QtCore import QEvent, Qt, QTimerEvent
from PySide6.QtGui import QEnterEvent, QEventPoint, QTouchEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.display_preferences import STARTUP_FULLSCREEN, STARTUP_PLUGIN_ID, STARTUP_SKILLS_VISIBLE
from core.i18n import get_language_manager
from ui.settings import SettingsPage


def _occupy_display_keys(host, busy=True):
    """模拟桌面已占用两个固定键，不能假设 F11、F12 总能抵达应用。"""
    catalog = host.service.catalog
    taken = frozenset(("F11", "F12")) if busy else frozenset()
    catalog.policy = replace(catalog.policy, occupied=taken)
    host.service.retranslate()


def _startup(host, qtbot):
    """从真实启动偏好和面板 ID 打开已注册插件。"""
    host.manager.get_sorted_plugins.side_effect = lambda scope: [("plugin", host.a)] if scope == "official" else []
    host.manager.get_official_plugins.return_value = [host.a]
    host.manager.get_thirdparty_plugins.return_value = []
    window = host.window
    window.skills_panel.load_skills_from_manager()
    values = {STARTUP_FULLSCREEN: True, STARTUP_SKILLS_VISIBLE: False, STARTUP_PLUGIN_ID: "A"}
    host.store.get_plugin_data.side_effect = lambda owner, key, ns, default: values.get(key, default)
    assert not window.isVisible()
    window.show_at_startup()
    # X11 在窗口映射前可能丢弃激活请求，先等真实窗口可见，再请求输入焦点。
    assert QTest.qWaitForWindowExposed(window)
    window.raise_()
    window.activateWindow()
    qtbot.waitUntil(lambda: window.isActiveWindow() and host.a.page is not None and host.a.page.isVisible())
    assert window.isFullScreen() and window.skills_panel.isHidden()
    qtbot.waitUntil(lambda: window.work_area.get_widget().size() == window.size())
    return window._display_actions.recovery


def _click_menu(qtbot, edge, action):
    qtbot.waitUntil(edge.menu.isVisible)
    assert action.isVisible()
    position = edge.menu.actionGeometry(action).center()
    qtbot.mouseClick(edge.menu, Qt.MouseButton.LeftButton, pos=position)
    qtbot.waitUntil(lambda: not edge.menu.isVisible())


def _deliver(edge, center, input_type, qtbot):
    """只在目标应用内投递，避免其他进程的置顶窗口改变全桌面的命中结果。"""
    scene = edge.mapTo(edge.window(), center)
    screen = edge.mapToGlobal(center)
    if input_type == "click":
        qtbot.mouseClick(edge, Qt.MouseButton.LeftButton, pos=center)
    elif input_type == "touch":
        device = QTest.createTouchDevice()
        pairs = ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed),
                 (QEvent.Type.TouchEnd, QEventPoint.State.Released))
        for kind, state in pairs:
            point = QEventPoint(0, state, scene, screen)
            assert QApplication.sendEvent(edge, QTouchEvent(kind, device, touchPoints=[point]))
    else:
        # 与其他真实窗口共享桌面时，不依赖系统鼠标继续静止在合成的坐标上。
        enter = QEnterEvent(center, scene, screen)
        QApplication.sendEvent(edge, enter)
        assert edge._hover.isActive() and not edge.menu.isVisible()
        QApplication.sendEvent(edge, QEvent(QEvent.Type.Leave))
        assert not edge._hover.isActive()
        QApplication.sendEvent(edge, QEnterEvent(center, scene, screen))
        assert edge._hover.isActive() and edge._hover.isSingleShot()
        QApplication.sendEvent(edge._hover, QTimerEvent(edge._hover.timerId()))
        assert not edge._hover.isActive()


@pytest.mark.parametrize("input_type", ("click", "hover", "touch"))
def test_kiosk_recovers_without_any_shortcut(unshown_desktop, qtbot, input_type):
    """真实窗口顶边接受点击、悬停、轻触，动作不写偏好、不重开插件。"""
    h = unshown_desktop
    _occupy_display_keys(h)
    edge = _startup(h, qtbot)
    assert not h.window._display_actions.full_screen.shortcuts()
    assert not h.window._display_actions.skills_visible.shortcuts()
    center = edge.rect().center()
    assert h.window.childAt(edge.mapTo(h.window, center)) is edge
    assert QTest.qWaitForWindowExposed(h.window)
    _deliver(edge, center, input_type, qtbot)
    _click_menu(qtbot, edge, edge.restore_panel)
    qtbot.waitUntil(h.window.skills_panel.isVisible)
    qtbot.waitUntil(h.window.isActiveWindow)
    qtbot.mouseClick(edge, Qt.MouseButton.LeftButton, pos=center)
    _click_menu(qtbot, edge, edge.leave_fullscreen)
    qtbot.waitUntil(lambda: not h.window.isFullScreen())
    assert edge.isHidden() and h.window.menuBar().isVisible()
    assert h.a.roots == 1 and h.a.page.isVisible()
    h.store.set_plugin_data.assert_not_called()


def test_hints_follow_available_bindings_in_all_languages(desktop):
    """切换语言和桌面占用后，空态链接与启动选项不再引用无效快捷键。"""
    h = desktop
    languages = get_language_manager()
    previous = languages.current_language()
    h.window._display_actions.skills_visible.trigger()
    placeholder = h.window.work_area.work_placeholder
    h.window._show_settings(SettingsPage.STARTUP)
    page = h.window._settings_dialog.stack.currentWidget()
    try:
        for language in ("zh", "en", "ru", "fr"):
            languages.set_language(language)
            for busy in (True, False):
                _occupy_display_keys(h, busy)
                QApplication.processEvents()
                assert ("F11" in page._full_row.note.text()) is not busy
                assert ("F12" in page._skills_row.note.text()) is not busy
                assert ("F12" in placeholder.text()) is not busy
                assert page._full_row.note.text() and "show-skills" in placeholder.text()
    finally:
        languages.set_language(previous)
