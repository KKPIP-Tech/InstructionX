"""技能区导航的销毁、换页与排队事件，独立重放 check-invariants 的六事件模型。"""

from itertools import permutations

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QScrollArea, QWidget
from shiboken6 import isValid

from core.i18n import I18nSettingsStore, LanguageManager
from ui.skills_panel.scroll_navigation import SkillsScrollNavigator
from utils.logging_tools import LoggerManager


_AFTER = {
    "resize": (),
    "select": (),
    "delete_old": ("resize",),
    "delete_current": ("select",),
    "delete_nav": ("resize", "select"),
    "deliver": ("resize",),
}


def _legal(order):
    """每个事件必须在全部前置事件后发生。"""
    return all(order.index(dep) < order.index(key) for key, deps in _AFTER.items() for dep in deps)


def _delete(widget):
    """精确送达目标控件的延时删除，不提前消费导航计时器。"""
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(widget, QEvent.Type.DeferredDelete)


def _check(nav, current):
    """有效页点击只前进一页，页或导航已删除时不得访问 Qt 僵尸对象。"""
    nav.refresh()
    if not isValid(nav):
        nav._scroll_page(1)
        return
    assert all(isValid(area) for area in nav._watched_scroll_areas)
    if not isValid(current):
        assert nav.isHidden()
        nav._scroll_page(1)
        return
    assert nav._current_scroll_area is current and not nav.isHidden()
    assert current in nav._watched_scroll_areas
    bar = current.horizontalScrollBar()
    bar.setValue(0)
    QTest.mouseClick(nav.right_btn, Qt.MouseButton.LeftButton)
    assert bar.value() == bar.pageStep()


def _replay(qapp, order):
    """真实 Qt 控件接收尺寸事件、滚动点击与页面切换。"""
    parent = QWidget()
    nav = SkillsScrollNavigator(parent)
    old, new = QScrollArea(parent), QScrollArea(parent)
    for area in (old, new):
        area.horizontalScrollBar().setRange(0, 100)
        area.horizontalScrollBar().setPageStep(20)
        nav.watch(area)
        nav.watch(area)
    nav.set_active(True)
    nav.set_current(old)
    current = old
    events = {
        "resize": lambda: nav.eventFilter(old.viewport(), QEvent(QEvent.Type.Resize)),
        "select": lambda: nav.set_current(new),
        "delete_old": lambda: _delete(old),
        "delete_current": lambda: _delete(new),
        "delete_nav": lambda: _delete(nav),
        "deliver": qapp.processEvents,
    }
    try:
        for step in order:
            events[step]()
            if step == "select":
                current = new
            _check(nav, current)
    finally:
        _delete(parent)
        qapp.processEvents()


def test_all_legal_navigation_orders(qapp, tmp_path, mock_logger, monkeypatch):
    """完整枚举六事件的 70 条合法序列，失败时输出可重放顺序。"""
    # 测试单独运行时也要使用隔离配置和日志，不依赖其他窗口预热语言服务。
    monkeypatch.setattr(LoggerManager, "_instance", mock_logger)
    monkeypatch.setattr(LanguageManager, "_instance", None)
    LanguageManager(settings_store=I18nSettingsStore(tmp_path / "config"))
    orders = [order for order in permutations(_AFTER) if _legal(order)]
    assert len(orders) == 70
    for order in orders:
        try:
            _replay(qapp, order)
        except (AssertionError, RuntimeError) as error:
            raise AssertionError(order) from error
