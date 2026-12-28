"""快捷键集成测试使用真实主窗口、焦点控件和可控的假插件。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QLineEdit

from core.interfaces import CommandResult, CommandStatus
from ui.main_window import InstructionXMainWindow


class Page(QLineEdit):
    """允许在 show 或 hide 事件内同步重入切页。"""

    on_hide = None
    on_show = None

    def showEvent(self, event):
        """先消费一次性钩子，避免再次 show 时循环调用。"""
        super().showEvent(event)
        callback, self.on_show = self.on_show, None
        if callback:
            callback()

    def hideEvent(self, event):
        """按 Qt 真实顺序模拟页面隐藏回调。"""
        super().hideEvent(event)
        callback, self.on_hide = self.on_hide, None
        if callback:
            callback()


class FakePlugin:
    """跟踪根控件、内部文档、处理器和实际写入。A 不缓存，B 有两个文档，C 只读。"""

    skill_icon = QIcon()
    skill_description = "工作区"

    def __init__(self, key):
        self.plugin_id = key
        self.plugin_name = "同名插件"
        self.roots = 0
        self.page = None
        self.documents = [7, 4]
        self.current = 0
        self.writes = []
        self.save = Mock(side_effect=self._save)
        self.predicate = Mock(return_value=True)
        self.fail = False
        self.prepare = lambda widget: None

    def get_widget(self, parent):
        """对比无缓存和复用缓存的插件。"""
        if self.fail:
            raise RuntimeError("演示加载失败")
        if self.page is None or self.plugin_id == "A":
            self.roots += 1
            self.page = Page(parent)
            self.prepare(self.page)
        return self.page

    def _save(self, ctx):
        assert ctx.root is self.page
        self.writes.append((self.current, self.documents[self.current]))
        return CommandResult(CommandStatus.SUCCESS)


@pytest.fixture
def unshown_desktop(qtbot, mocker):
    """构造尚未显示的主窗口，隔离插件与偏好，支持从第一次显示起核实启动布局。"""
    provider = mocker.patch("ui.main_window.DataProvider").return_value
    provider.get_plugin_data.side_effect = lambda _id, key, ns, default: default
    manager = mocker.patch("ui.main_window.PluginManager").return_value
    manager.get_plugin_load_failures.return_value = []
    manager.get_service_health_issues.return_value = {}
    mocker.patch("ui.main_window.TrayIconManager")
    window = InstructionXMainWindow()
    qtbot.addWidget(window)
    service = window._shortcuts
    feedback = [mocker.patch(f"ui.shortcuts.service.Notification.{k}") for k in ("success", "error", "info")]
    objects = SimpleNamespace(window=window, service=service, manager=manager, store=provider)
    objects.success, objects.error, objects.info = feedback
    objects.install = lambda key, extra=None: _install(service, key, extra)
    objects.a, objects.b, objects.c = [objects.install(key) for key in "ABC"]
    manager.get_all_plugins.return_value = [objects.a, objects.b, objects.c]
    objects.open = lambda plugin: _activate(qtbot, window, plugin)
    objects.press = lambda: _save_key(qtbot)
    yield objects
    if window._settings_dialog:
        window._settings_dialog.reject()
    window.prepare_shutdown()
    window.hide()


@pytest.fixture
def desktop(unshown_desktop, qtbot):
    """普通交互用例等待窗口实际激活后才发送按键。"""
    window = unshown_desktop.window
    window.show()
    window.raise_()
    window.activateWindow()
    qtbot.waitUntil(lambda: QApplication.activeWindow() is window and window.windowHandle().isExposed())
    return unshown_desktop


def _install(service, key, extra):
    plugin = FakePlugin(key)
    with service.registry.loading(key) as batch:
        plugin.owner = batch.owner
        plugin.commands = batch.commands
        if key != "C":
            plugin.handle = batch.commands.provide_save(plugin.save, enabled_when=plugin.predicate)
        if extra:
            extra(plugin)
        batch.publish(plugin)
    return plugin


def _activate(qtbot, window, plugin):
    window._on_skill_clicked(plugin)
    plugin.page.setFocus()
    qtbot.waitUntil(plugin.page.hasFocus)


def _save_key(qtbot):
    widget = QApplication.focusWidget()
    assert widget is not None
    qtbot.keyClick(widget, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
