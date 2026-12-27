"""工作区切页、错误重试、销毁与旧插件根控件兼容性。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QDialog, QLabel, QWidget
from shiboken6 import isValid

from core.interfaces import IPlugin
from core.plugin.plugin_interface import IPlugin as CachedPlugin
from ui.main_window import InstructionXMainWindow
from ui.work_area.work_area import WorkArea


class _Fresh(IPlugin):
    """接口基类默认每次请求创建新页面。"""

    plugin_name = "无缓存插件"

    def _create_widget(self, parent=None, data_provider=None):
        return QWidget(parent)


class _Cached(CachedPlugin):
    """旧版框架插件基类提供控件缓存。"""

    plugin_name = "缓存插件"

    def _create_widget(self, parent=None, data_provider=None):
        return QWidget(parent)


def _drain():
    """按事件类型冲刷删除，避免固定时间等待。"""
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def host(qtbot):
    """创建真实工作区并使用主窗口原槽，隔离插件目录。"""
    parent = QWidget()
    qtbot.addWidget(parent)
    window = SimpleNamespace(parent=parent, work_area=WorkArea(parent), _logger=Mock(), _quit_requested=False)
    window._on_skill_clicked = lambda plugin: InstructionXMainWindow._on_skill_clicked(window, plugin)
    return window


def test_reuse_and_retire_roots(host):
    """旧缓存插件切回保持身份，非缓存根及隐藏根在清空后失效。"""
    cached, fresh = _Cached(), _Fresh()
    host._on_skill_clicked(cached)
    root = cached._cached_widget
    created = []
    for _ in range(5):
        host._on_skill_clicked(fresh)
        created.append(host.work_area.work_layout.itemAt(0).widget())
        host._on_skill_clicked(cached)
        _drain()
        assert cached._cached_widget is root and isValid(root)
    assert sum(map(isValid, created)) <= 1
    host.work_area.clear()
    _drain()
    assert all(not isValid(widget) for widget in [root, *created])


@pytest.mark.parametrize("throws", [False, True])
def test_only_current_error_can_retry(host, throws):
    """失败后仅当前错误允许重试，过期链接及未转义插件名不能触发动作。"""
    getter = Mock(return_value=None, side_effect=RuntimeError("加载失败") if throws else None)
    plugin = SimpleNamespace(plugin_id="old", plugin_name="<test>", get_widget=getter)
    host._on_skill_clicked(plugin)
    errors = []
    for _ in range(6):
        label = host.work_area.work_layout.itemAt(0).widget()
        assert isinstance(label, QLabel) and "&lt;test&gt;" in label.text()
        assert host._active_plugin is None
        errors.append(label)
        label.linkActivated.emit("retry")
    errors[0].linkActivated.emit("retry")
    assert getter.call_count == 7
    _drain()
    assert not any(map(isValid, errors))
    getter.side_effect = None
    getter.return_value = QWidget(host.work_area.get_widget())
    host.work_area.work_layout.itemAt(0).widget().linkActivated.emit("retry")
    _drain()
    assert host._active_plugin is plugin
    assert host.work_area.work_layout.itemAt(0).widget() is getter.return_value


def test_reentrant_click_cannot_replace_newer_selection(host):
    """旧插件在创建中处理事件时，已经完成的新选择不得被覆盖。"""
    current = _Cached()
    def create(parent):
        host._on_skill_clicked(current)
        return QWidget(parent)

    host._on_skill_clicked(SimpleNamespace(plugin_name="A", get_widget=create))
    assert host._active_plugin is current
    assert host.work_area.work_layout.count() == 1
    assert host.work_area.work_layout.itemAt(0).widget() is current._cached_widget


@pytest.mark.parametrize("throws", [False, True])
def test_failed_mount_leaves_no_unclaimed_children(host, throws):
    """失败构造产生的半成品必须回收，已有页面和其他父级下的对象不得被波及。"""
    area = host.work_area
    existing = QWidget(area.get_widget())
    partial, external = [], []

    def create(parent):
        partial.append(QWidget(parent))
        external.append(QWidget(host.parent))
        external.append(QDialog(parent))
        if throws:
            raise RuntimeError("页面初始化失败")
        return None

    plugin = SimpleNamespace(plugin_name="失败插件", get_widget=create)
    for _ in range(3):
        host._on_skill_clicked(plugin)
        _drain()
    assert all(not isValid(page) for page in partial)
    assert all(isValid(page) for page in [existing, *external])
    assert area.work_layout.count() == 1


def test_switch_during_hide_preserves_latest_selection(host):
    """旧页 hideEvent 中触发新选择，外层请求不应清走新选择或继续创建。"""
    area = host.work_area
    area.get_widget().show()
    host.parent.show()
    last = _Cached()

    class SwitchOnHide(QWidget):
        """模拟插件在隐藏的同步信号中发起新选择。"""

        def hideEvent(self, event):
            """只在首次隐藏时重入宿主。"""
            super().hideEvent(event)
            host._on_skill_clicked(last)

    first = SimpleNamespace(plugin_name="A", get_widget=lambda parent: SwitchOnHide(parent))
    middle = SimpleNamespace(plugin_name="B", get_widget=Mock(side_effect=lambda parent: QWidget(parent)))
    host._on_skill_clicked(first)
    assert area.work_layout.itemAt(0).widget().isVisible()
    host._on_skill_clicked(middle)
    assert host._active_plugin is last
    assert area.work_layout.count() == 1
    assert area.work_layout.itemAt(0).widget() is last._cached_widget
    middle.get_widget.assert_not_called()


def test_ancestor_return_does_not_reparent_or_delete_host(host):
    """错误返回工作区容器或主窗时，不允许布局将宿主重新挂载到自身。"""
    area = host.work_area
    for root in (area.get_widget(), host.parent):
        plugin = SimpleNamespace(plugin_name="异常控件", get_widget=Mock(return_value=root))
        host._on_skill_clicked(plugin)
        _drain()
        assert host._active_plugin is None
        assert isValid(root) and area.get_widget().parentWidget() is host.parent
        assert isinstance(area.work_layout.itemAt(0).widget(), QLabel)
