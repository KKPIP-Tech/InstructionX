"""命令提示只能反馈当前页面，不能改变下一次按键的焦点。"""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QWidget
from shiboken6 import isValid

from core.interfaces import CommandResult, CommandStatus
from ui.shortcuts.feedback import CommandFeedback


def _real_feedback(desktop):
    """本组走真实回执展示，其余用例只统计各类回执。"""
    desktop.service.feedback = CommandFeedback(desktop.window)
    desktop.open(desktop.b)
    return desktop.service.feedback


def _closed(notice):
    return not isValid(notice) or not notice.isVisible()


def test_two_saves_keep_focus_and_switch_clears_feedback(desktop, qtbot):
    """使用当前系统的真实通知连续保存，再切换到只读页，旧提示必须消失。"""
    h = desktop
    feedback = _real_feedback(h)
    h.press()
    first = feedback._notice
    assert first.isVisible()
    qtbot.wait(100)
    assert QApplication.activeWindow() is h.window and h.b.page.hasFocus()
    h.press()
    second = feedback._notice
    assert second.isVisible() and _closed(first)
    assert h.b.writes == [(0, 7), (0, 7)]
    h.open(h.c)
    assert feedback._notice is None and _closed(second)


@pytest.mark.parametrize("platform", ["wayland", "wayland-egl"])
def test_wayland_uses_plain_inline_feedback(desktop, mocker, platform, qtbot):
    """Wayland 不能创建抢焦点的工具窗口。消息仅显示纯文本，提示不阻拦鼠标操作。"""
    h = desktop
    feedback = _real_feedback(h)
    mocker.patch("ui.shortcuts.feedback.QGuiApplication").platformName.return_value = platform
    notify = mocker.patch("ui.shortcuts.feedback.Notification.notify")
    message = "<b>写入失败</b>"
    h.b.save.side_effect = lambda _: CommandResult(CommandStatus.FAILED, message)
    h.press()
    notice = feedback._notice
    assert not notify.called and notice is h.window.findChild(QWidget, "shortcutNotice")
    assert not notice.isWindow() and notice.parentWidget() is h.window
    assert notice.type() == "error" and message in notice.accessibleName()
    assert notice.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert all(label.textFormat() == Qt.TextFormat.PlainText for label in notice.findChildren(QLabel))
    before = notice.x()
    delta = 80
    width = h.window.width() + delta
    h.window.resize(width, h.window.height())
    # X11 仍可能排着首次显示时的旧尺寸通知，先等窗口管理器确认新尺寸。
    QApplication.processEvents()
    qtbot.waitUntil(lambda: h.window.width() == h.window.windowHandle().width() == width)
    assert notice.x() == before + delta and h.window.rect().contains(notice.geometry())
    feedback.error("操作" * 65, "目标目录不可写。\n" * 160)
    long_notice = feedback._notice
    QApplication.processEvents()
    assert h.window.rect().contains(long_notice.geometry())
    assert long_notice.height() == long_notice.sizeHint().height()
    assert "…" in "".join(label.text() for label in long_notice.findChildren(QLabel))
    assert h.b.page.hasFocus()


def test_expiry_does_not_close_next_notice(desktop, mocker, qtbot):
    """前一条的计时器不得提前关闭下一条提示，移除已到期提示可重复调用。"""
    feedback = _real_feedback(desktop)
    mocker.patch("ui.shortcuts.feedback.QGuiApplication").platformName.return_value = "wayland"
    mocker.patch("ui.shortcuts.feedback._DURATION_MS", 20)
    feedback.info("提示", "无更改")
    first = feedback._notice
    mocker.patch("ui.shortcuts.feedback._DURATION_MS", 4000)
    feedback.info("提示", "已更换")
    second = feedback._notice
    qtbot.wait(60)
    assert _closed(first) and second.isVisible() and second.type() == "info"
    mocker.patch("ui.shortcuts.feedback._DURATION_MS", 20)
    feedback.success("保存", "成功")
    last = feedback._notice
    assert _closed(second) and last.type() == "success"
    qtbot.waitUntil(lambda: _closed(last))
    feedback.clear()
    feedback.clear()
    assert feedback._notice is None and desktop.b.page.hasFocus()
