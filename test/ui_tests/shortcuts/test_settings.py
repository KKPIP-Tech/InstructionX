"""快捷键页的按键反查、录制、切页和提交行为。"""

from unittest.mock import Mock, patch

import pytest
from PySide6.QtCore import QEvent, QKeyCombination, QTimer, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton

from core.commands.builtins import FULL_SCREEN, GITHUB_KEYS, MANAGE_PLUGINS, PROVIDERS, SAVE, SKILLS_PANEL
from core.commands.preferences import EXTENDED_WAIT_MS, STORAGE_KEY
from core.i18n import get_language_manager, tr
from ui.settings import SettingsPage
from ui.settings.shortcuts import page as module
from ui.settings.shortcuts.entries import Filter, combinations
from ui.shortcuts.codec import native, parse


_CTRL = Qt.KeyboardModifier.ControlModifier
_BUTTON = QMessageBox.StandardButton


@pytest.fixture
def opened(desktop, qtbot, qapp):
    """从设置菜单进入，关闭时确保失败用例也不会残留模态确认框。"""
    host = desktop
    host.open(host.a)
    host.window._action_settings.trigger()
    dialog = host.window._settings_dialog
    assert SettingsPage.SHORTCUTS not in dialog._pages
    dialog.buttons.button(dialog.picker.findData(SettingsPage.SHORTCUTS)).click()
    page = dialog.stack.currentWidget()
    qtbot.waitUntil(lambda: qapp.activeWindow() is dialog and page.isVisible())
    yield host, dialog, page
    if host.window._settings_dialog:
        with patch.object(module, "leave_choice", return_value=_BUTTON.Discard):
            dialog.reject()


def _shown(page):
    return {key for key, row in page.body.cards.items() if not row.isHidden()}


def _press(page, qtbot, text, *, finish=True):
    capture = page.tools.recorder.capture
    qtbot.waitUntil(capture.hasFocus)
    for value in parse(text):
        step = QKeyCombination.fromCombined(value)
        qtbot.keyClick(capture, step.key(), step.keyboardModifiers())
    if finish:
        page.tools.recorder.finish.click()


def _binding_button(page, command, text, label):
    row = page.body.cards[command]
    for button in row.details.findChildren(QPushButton):
        if button.text() == tr("shortcuts", label) and button.property("binding") == parse(text):
            return button
    raise AssertionError(label)


@pytest.mark.parametrize("text,key", [("Ctrl+S", SAVE), ("Ctrl+Z", "standard.undo"),
                                       ("F11", FULL_SCREEN), ("F12", SKILLS_PANEL)])
def test_reverse_lookup_and_recording_do_not_trigger_shortcuts(opened, qtbot, text, key):
    """反查固定键不派发业务操作。Esc 先取消录制，再按一次关闭整个窗口。"""
    h, dialog, page = opened
    original = h.window.skills_panel.isVisible()
    page.tools.find.click()
    _press(page, qtbot, text)
    assert key in _shown(page) and page.body.cards[key].edit.isHidden()
    assert not page.draft.dirty
    page.tools.search.clear()
    page.body.cards[GITHUB_KEYS].edit.click()
    _press(page, qtbot, text, finish=False)
    qtbot.keyClick(page.tools.recorder.capture, Qt.Key.Key_Escape)
    assert not page.tools.recorder.isVisible() and dialog.isVisible()
    assert h.window.skills_panel.isVisible() == original and not h.window.isFullScreen()
    assert not h.a.writes and not page.draft.dirty
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    assert h.window._settings_dialog is None


def test_alias_replacement_removal_and_timeout_use_one_draft(opened, qtbot, mocker):
    """按真实行内按钮添加连续键和更改、移除备选，变更前后只有应用会写盘。"""
    h, dialog, page = opened
    row = page.body.cards[MANAGE_PLUGINS]
    row.edit.click()
    row.add.click()
    _press(page, qtbot, "Ctrl+K, Ctrl+F")
    assert page.draft.requested(MANAGE_PLUGINS) == (parse("Ctrl+P"), parse("Ctrl+K, Ctrl+F"))
    _binding_button(page, MANAGE_PLUGINS, "Ctrl+P", "replace").click()
    _press(page, qtbot, "F7")
    _binding_button(page, MANAGE_PLUGINS, "F7", "remove").click()
    page.tools.wait.setCurrentIndex(1)
    page.tools.wait.activated.emit(1)
    assert not h.store.set_plugin_data.called and page.draft.wait_ms == EXTENDED_WAIT_MS
    assert h.window._action_plugin_manage.shortcut().toString() == "Ctrl+P"
    assert page.apply.isEnabled() and page.discard.isVisible()
    page.apply.click()
    assert not page.draft.dirty and not page.apply.isEnabled()
    payload = h.store.set_plugin_data.call_args.args[2]
    assert payload == {"version": 1, "overrides": {MANAGE_PLUGINS: ["Ctrl+K, Ctrl+F"]},
                       "timeout_ms": EXTENDED_WAIT_MS}
    assert h.store.set_plugin_data.call_count == 1
    assert not h.window._action_plugin_manage.shortcut().toString()
    mocker.patch.object(module, "confirm", return_value=True)
    page.restore.click()
    assert page.draft.dirty and page.tools.wait.currentIndex() == 0
    page.discard.click()
    assert not page.draft.dirty and page.tools.wait.currentIndex() == 1
    assert dialog.stack.currentWidget() is page


@pytest.mark.parametrize("transfer", [True, False])
def test_global_transfer_requires_explicit_consent(opened, qtbot, transfer, qapp):
    """实际转移对话框默认取消，并展示原命令、目标、来源和前后值。"""
    h, _, page = opened
    notes = []

    def choose():
        box = qapp.activeModalWidget()
        if isinstance(box, QMessageBox):
            notes.append((box.text(), box.defaultButton() == box.button(_BUTTON.Cancel)))
            box.button(_BUTTON.Yes if transfer else _BUTTON.Cancel).click()

    page.body.cards[GITHUB_KEYS].edit.click()
    _press(page, qtbot, "Ctrl+P", finish=False)
    QTimer.singleShot(0, choose)
    page.tools.recorder.finish.click()
    message, default_cancel = notes[0]
    assert default_cancel and "→" in message
    assert all(value in message for value in (MANAGE_PLUGINS, GITHUB_KEYS, tr("shortcuts", "global")))
    assert page.draft.dirty == transfer and not h.store.set_plugin_data.called
    assert page.draft.requested(GITHUB_KEYS) == ((parse("Ctrl+P"),) if transfer else ())
    if transfer:
        page.apply.click()
        assert h.window._action_github_keys.shortcut().toString() == "Ctrl+P"
        assert not h.window._action_plugin_manage.shortcuts()


@pytest.mark.parametrize("route", ["rail", "picker", "close", "escape"])
@pytest.mark.parametrize("choice", [_BUTTON.Save, _BUTTON.Discard, _BUTTON.Cancel])
def test_dirty_exit_preserves_navigation_and_edits(opened, qtbot, mocker, choice, route):
    """侧栏、窄屏选择器、Esc 与窗口关闭具有一致的保存语义。"""
    h, dialog, page = opened
    ask = mocker.patch.object(module, "leave_choice", return_value=choice)
    page.body.cards[MANAGE_PLUGINS].edit.click()
    page.body.cards[MANAGE_PLUGINS].unbind.click()
    assert page.draft.dirty
    if route == "picker":
        dialog.resize(540, 390)
        dialog.picker.setCurrentIndex(0)
        dialog.picker.activated.emit(0)
    elif route == "rail":
        dialog.buttons.button(0).click()
    elif route == "close":
        dialog.close()
    else:
        qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    ask.assert_called_once()
    assert h.store.set_plugin_data.call_count == int(choice == _BUTTON.Save)
    if choice == _BUTTON.Cancel:
        assert dialog.isVisible() and page.isVisible() and page.draft.dirty
        assert dialog.picker.currentData() == SettingsPage.SHORTCUTS
        assert dialog.buttons.checkedId() == dialog._categories.index(SettingsPage.SHORTCUTS)
    elif route in ("rail", "picker"):
        assert not page.draft.dirty and dialog.picker.currentData() == SettingsPage.APPEARANCE
    else:
        assert h.window._settings_dialog is None


def test_errors_leave_draft_and_assignment_in_place(opened, qtbot, mocker):
    """写入失败留在原页，已生效按键无变化，用户可再次应用。"""
    h, dialog, page = opened
    show = mocker.patch.object(module.QMessageBox, "warning")
    mocker.patch.object(module, "leave_choice", return_value=_BUTTON.Save)
    page.body.cards[GITHUB_KEYS].edit.click()
    _press(page, qtbot, "Ctrl+S")
    assert not h.a.writes and not page.draft.dirty
    assert show.call_args.args[-1] == tr("shortcuts", "problem.fixed")
    page.body.cards[GITHUB_KEYS].edit.click()
    _press(page, qtbot, "F8")
    h.store.set_plugin_data.side_effect = OSError()
    dialog.select_page(SettingsPage.ABOUT)
    assert dialog.stack.currentWidget() is page and page.draft.dirty
    assert show.call_args.args[-1] == tr("shortcuts", "issue.write")
    assert not h.window._action_github_keys.shortcuts()
    h.store.set_plugin_data.side_effect = None
    page.apply.click()
    assert not page.draft.dirty and h.window._action_github_keys.shortcut().toString() == "F8"


def test_ignore_modifier_autorepeat_and_reject_third_step(opened, qtbot, qapp):
    """录制不会接收长按、纯修饰和被截断的三段序列。"""
    _, _, page = opened
    page.tools.find.click()
    editor = page.tools.recorder
    qapp.sendEvent(editor.capture, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_K, _CTRL, "", True))
    qtbot.keyClick(editor.capture, Qt.Key.Key_Control)
    assert not editor.steps and not editor.finish.isEnabled()
    _press(page, qtbot, "Ctrl+K, Ctrl+F", finish=False)
    _press(page, qtbot, "F8", finish=False)
    assert not editor.steps and not editor.finish.isEnabled()
    assert not page.draft.dirty


def test_plugin_search_filters_missing_overrides_and_future_version(opened):
    """动态发布插件无需创建 QWidget，按 ID、名称、来源搜索，清理失效项不覆盖未来版本。"""
    h, dialog, page = opened
    plugin = h.install("extra", lambda p: p.commands.register(
        "align", title="对齐", handler=Mock(), default_bindings=("F8",)))
    key = "plugin/extra/align"
    for term in ("对齐", "EXTRA/align", plugin.plugin_name):
        page.tools.search.setText(term)
        assert _shown(page) == {key}
    assert not plugin.roots
    page.tools.search.clear()
    page.tools.filter.setCurrentIndex(list(Filter).index(Filter.UNAVAILABLE))
    assert key in _shown(page)
    data = {"version": 1, "overrides": {"gone": ["F7"], MANAGE_PLUGINS: ["F6, F7, F8"]}}
    h.store.get_plugin_data.side_effect = lambda i, k, n, d: data if k == STORAGE_KEY else d
    h.service.load_preferences(lambda: h.store)
    page.tools.filter.setCurrentIndex(list(Filter).index(Filter.CONFLICT))
    assert _shown(page) == {MANAGE_PLUGINS}
    page.tools.filter.setCurrentIndex(0)
    assert page.body.cards["gone"].entry.missing
    page.body.cards["gone"].edit.click()
    assert "gone" not in page.body.cards and page.draft.dirty
    page.discard.click()
    data["version"] = 42
    h.service.load_preferences(lambda: h.store)
    assert not page.body.cards[MANAGE_PLUGINS].edit.isEnabled() and not page.restore.isEnabled()
    assert page.body.description.text() == tr("shortcuts", "issue.version")
    assert dialog.isVisible() and not h.store.set_plugin_data.called


def test_standard_keys_use_label_content_width(opened, qapp):
    """所有固定键和框架动作的首字母、末字母均应位于键帽实际可绘制范围内。"""
    _, _, page = opened
    qapp.processEvents()
    labels = page.body.findChildren(QLabel, "shortcutKeys")
    assert labels
    for label in labels:
        assert label.rect().contains(label.contentsRect())
        assert label.fontMetrics().horizontalAdvance(label.text()) <= label.contentsRect().width(), (
            label.accessibleName(), label.text(), label.contentsRect().width(),
        )


def test_long_alternatives_preserve_primary_and_complete_hint(opened, qtbot):
    """备选太多时保留完整首键与剩余个数，悬停和无障碍名称仍含全部原始按键。"""
    h, dialog, page = opened
    keys = ("Ctrl+/", *(f"F{number}" for number in range(1, 11)))
    command = "plugin/keycaps/alternatives"

    def register(plugin):
        plugin.commands.register("alternatives", title="长键位", handler=Mock(), default_bindings=keys)

    h.install("keycaps", register)
    qtbot.waitUntil(lambda: command in page.body.cards)
    row = page.body.cards[command]
    label = row.findChild(QLabel, "shortcutKeys")
    full = combinations(row.entry.requested)
    for width in (540, 1000):
        dialog.resize(width, 540)
        qtbot.waitUntil(lambda: row.isVisible() and row.width() <= page.body.viewport().width())
        assert label.accessibleName() == full and full in label.toolTip()
        assert label.text() == f"{native(parse(keys[0]))}  (+{len(keys) - 1})"
        assert label.fontMetrics().horizontalAdvance(label.text()) <= label.contentsRect().width()
        assert label.geometry().right() < row.edit.geometry().left()
    assert not page.draft.dirty and not h.a.writes


@pytest.mark.parametrize("language", ["zh", "en", "fr", "ru"])
def test_narrow_layout_keeps_shortcut_labels_clear_of_actions(opened, qtbot, language):
    """窄屏下键帽不盖住动作区，工具栏、页脚、编辑器和卡片均在可用范围内。"""
    _, dialog, page = opened
    manager = get_language_manager()
    previous = manager.current_language()
    try:
        dialog.resize(540, 390)
        page.body.cards[MANAGE_PLUGINS].edit.click()
        manager.set_language(language)
        qtbot.waitUntil(lambda: page.body.content.width() <= page.body.viewport().width())
        qtbot.waitUntil(lambda: page.body.cards[MANAGE_PLUGINS].edit.isVisible())
        for row in page.body.cards.values():
            if row.edit.isHidden():
                continue
            keycap = row.findChild(QLabel, "shortcutKeys") or row.findChild(QLabel, "shortcutEmpty")
            assert keycap.geometry().right() < row.edit.geometry().left()
            assert row.rect().contains(row.edit.geometry())
        assert page.footer.geometry().top() > page.body.geometry().bottom()
        assert page.footer.rect().contains(page.apply.geometry())
        assert page.footer.rect().contains(page.restore.geometry())
        assert page.tools.wait.width() >= page.tools.wait.fontMetrics().horizontalAdvance(page.tools.wait.currentText())
    finally:
        manager.set_language(previous)
