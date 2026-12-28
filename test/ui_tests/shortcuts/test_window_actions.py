"""窗口动作必须复用菜单实例，且可在 Qt 层一次更换备选键。"""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMainWindow

from core.commands import builtins
from ui.shortcuts.actions import WindowActions
from ui.shortcuts.codec import parse


def test_attach_exactly_once(qtbot):
    """禁止接入残缺映射，完整动作均为窗口级且不重复触发，固定键明确。"""
    window = QMainWindow()
    qtbot.addWidget(window)
    host = WindowActions(window)
    with pytest.raises(ValueError):
        host.attach({})
    actions = {name: QAction(window) for name in builtins.DEFAULTS}
    host.attach(actions)
    with pytest.raises(ValueError):
        host.attach(actions)
    assert window.actions() == list(actions.values())
    for name, action in actions.items():
        assert not action.autoRepeat() and action.shortcutContext() == Qt.ShortcutContext.WindowShortcut
        assert action.shortcuts() == [QKeySequence(key) for key in builtins.DEFAULTS[name]]
        assert host.commands[name].fixed == (name in builtins.FIXED)
    assert {builtins.FULL_SCREEN, builtins.SKILLS_PANEL} <= builtins.FIXED


def test_transfer_clears_old_before_installing_new(qtbot):
    """整个转移过程中均不会装入重复键或把两段序列截成首段。"""
    window = QMainWindow()
    qtbot.addWidget(window)
    host = WindowActions(window)
    new, old = QAction(window), QAction(window)
    host.add("new", new)
    host.add("old", old)
    host.install({"old": (parse("Ctrl+P"),)})
    observations = []
    new.changed.connect(lambda: observations.append(old.shortcuts()))
    host.install({"new": (parse("Ctrl+P"), parse("Ctrl+K, Ctrl+F"), parse("F8"))})
    assert observations and all(not keys for keys in observations)
    assert new.shortcuts() == [QKeySequence("Ctrl+P"), QKeySequence("F8")]
    assert old.shortcuts() == []
    with pytest.raises(ValueError):
        host.add("old", new)
