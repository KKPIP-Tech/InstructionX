"""六类设置中的 Provider 导航、退出语义、筛选和布局。"""

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QMessageBox

from core.i18n import tr
from core.llm.llm_provider import LLMProvider
from ui.settings import SettingsPage
from ui.settings.providers import page as page_module
from ui.settings.providers.prompts import Button


def test_six_categories_share_one_window_and_lazy_provider_page(providers):
    """普通入口不读提供商，原 Ctrl+L 直达同一个窗口，不启动运行时。"""
    window = providers.window
    window._action_settings.trigger()
    dialog = window._settings_dialog
    assert list(dialog._categories) == [
        SettingsPage.APPEARANCE, SettingsPage.PROVIDERS, SettingsPage.USAGE,
        SettingsPage.STARTUP, SettingsPage.SHORTCUTS, SettingsPage.ABOUT,
    ]
    assert dialog.stack.count() == 1
    assert SettingsPage.PROVIDERS not in dialog._pages
    assert window._action_llm_settings.shortcut().toString() == "Ctrl+L"
    window._action_llm_settings.trigger()
    page = dialog.stack.currentWidget()
    assert dialog is window._settings_dialog
    assert page is dialog._pages[SettingsPage.PROVIDERS]
    assert page.add.isVisible() and not page.cards and not page.footer.isVisible()
    assert page.find.isHidden() and page.retry.isHidden() and page.message.isHidden()
    providers.request.assert_not_called()
    assert LLMProvider._instance is None


@pytest.mark.parametrize("fullscreen", [False, True])
def test_window_shortcuts_open_only_the_requested_page(providers, qtbot, qapp, mocker, fullscreen):
    """普通窗口和隐藏标题栏的全屏窗口都响应一次 Ctrl+P、Ctrl+L。"""
    window = providers.window
    manage = mocker.patch("ui.main_window.PluginManagementDialog")
    window.show()
    window.raise_()
    window.activateWindow()
    # Windows 在首帧显示前就可能报告 isActiveWindow，此时 Qt 还没有快捷键接收窗口。
    qtbot.waitUntil(lambda: qapp.activeWindow() is window and window.windowHandle().isExposed())
    if fullscreen:
        qtbot.keyClick(window, Qt.Key.Key_F11)
        qtbot.waitUntil(window.isFullScreen)
    assert window.menuBar().isVisible() == (not fullscreen)
    qtbot.keyClick(window, Qt.Key.Key_P, Qt.KeyboardModifier.ControlModifier)
    manage.assert_called_once_with(window.plugin_manager, window)
    manage.return_value.exec.assert_called_once_with()
    assert window._settings_dialog is None
    with qtbot.waitSignal(window._action_llm_settings.triggered):
        qtbot.keyClick(window, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
    dialog = window._settings_dialog
    qtbot.waitUntil(lambda: qapp.activeWindow() is dialog and dialog.windowHandle().isExposed())
    assert dialog.stack.currentWidget() is dialog._pages[SettingsPage.PROVIDERS]
    assert dialog.stack.count() == 1
    assert window.isFullScreen() == fullscreen
    providers.request.assert_not_called()
    qtbot.keyClick(dialog, Qt.Key.Key_P, Qt.KeyboardModifier.ControlModifier)
    manage.return_value.exec.assert_called_once_with()
    dialog.reject()


def test_search_keeps_order_and_filters_by_model_and_name(opened, qtbot):
    """搜索仅命中公开名称、预设或模型字段，凭据和内部地址不参与检索。"""
    page = opened.page
    keys = tuple(page.cards)
    assert keys[0] == "deepseek" and keys[1].startswith("deepseek-")
    assert keys[-1] == opened.key
    qtbot.waitUntil(lambda: all(card._name.text() == card._name.accessibleName() for card in page.cards.values()))
    page.find.click()
    for term, expected in (
        ("DEEPSEEK", keys[:2]), ("测试聊天", keys[-1:]), ("reMOTE", keys[-1:]),
        ("synthetic-local-secret", ()), ("localhost:1234", ()), ("", keys),
    ):
        page.search.setText(term)
        assert tuple(key for key, card in page.cards.items() if not card.isHidden()) == expected
        assert page.message.isVisible() == (not expected)
    page.find.click()
    assert page.search.isHidden()
    opened.request.assert_not_called()


@pytest.mark.parametrize("language", ["zh", "en", "fr", "ru"])
def test_editor_keeps_draft_in_narrow_window_after_translation(opened, qtbot, language):
    """不同语言及窄屏布局下旧密钥不进输入框，长名称不会推走底部按钮。"""
    page, dialog = opened.page, opened.dialog
    page.cards[opened.key].edit.click()
    editor = page.editor
    assert editor.fields.key.text() == ""
    assert "synthetic" not in editor.fields.key.placeholderText()
    editor.fields.name.setText("long-name" * 100)
    editor.fields.key.setText("synthetic-replacement")
    editor.advanced.setChecked(True)
    dialog.resize(540, 410)
    opened.host.languages.set_language(language)
    qtbot.waitUntil(lambda: not dialog.picker.isHidden() and page.footer.isVisible())
    assert editor is page.editor and editor.advanced.isChecked()
    assert editor.fields.name.text() == "long-name" * 100
    assert editor.fields.key.text() == "synthetic-replacement"
    assert editor.draft.config.embedding_model == "embed"
    assert page.body.content.width() <= page.body.viewport().width()
    assert page.save.text() == tr("common", "save")
    assert page.footer.geometry().top() > page.body.geometry().bottom()
    assert page.footer.rect().contains(page.save.geometry())
    assert page.footer.rect().contains(page.cancel.geometry())
    opened.request.assert_not_called()


@pytest.mark.parametrize("exit_path", ["rail", "picker", "close", "escape", "other", "add"])
def test_stay_keeps_original_selection_and_dirty_editor(opened, mocker, qtbot, exit_path):
    """所有离开路径点击继续后，侧栏、下拉框、当前行及修改保持同步。"""
    page, dialog = opened.page, opened.dialog
    page.cards[opened.key].edit.click()
    editor = page.editor
    editor.fields.name.setText("保留")
    old_version = opened.store.version
    ask = mocker.patch.object(page_module, "leave_choice", return_value=Button.Cancel)
    if exit_path == "picker":
        dialog.resize(570, 400)
        dialog.picker.setCurrentIndex(0)
        dialog.picker.activated.emit(0)
    else:
        actions = {
            "rail": dialog.buttons.button(0).click,
            "close": dialog.close,
            "escape": lambda: qtbot.keyClick(editor.fields.name, Qt.Key.Key_Escape),
            "other": page.cards["deepseek"].edit.click,
            "add": page.add.click,
        }
        actions[exit_path]()
    ask.assert_called_once()
    assert dialog.isVisible() and dialog.stack.currentWidget() is page
    assert dialog.buttons.checkedId() == dialog._categories.index(SettingsPage.PROVIDERS)
    assert dialog.picker.currentData() == SettingsPage.PROVIDERS
    assert page.editor is editor and editor.fields.name.text() == "保留"
    assert opened.store.version == old_version


def test_escape_closes_one_layer_at_a_time(opened, qtbot):
    """未改动时首次 Esc 收起当前行，第二次 Esc 退出设置。"""
    page, dialog = opened.page, opened.dialog
    page.cards[opened.key].edit.click()
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.isVisible() and page.editor is None and page.footer.isHidden()
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    assert opened.window._settings_dialog is None


@pytest.mark.parametrize("choice", [Button.Save, Button.Discard, Button.Cancel])
def test_real_leave_box_honors_button(opened, choice, qapp):
    """操作真实模态按钮，确认三个返回值与保存、丢弃、继续编辑分别对应。"""
    page, dialog = opened.page, opened.dialog
    page.cards[opened.key].edit.click()
    page.editor.fields.name.setText("编辑过的名字")
    seen = []

    def press_button():
        box = qapp.activeModalWidget()
        if isinstance(box, QMessageBox):
            seen.append(box.defaultButton() == box.button(Button.Cancel))
            box.button(choice).click()

    QTimer.singleShot(0, press_button)
    dialog.select_page(SettingsPage.ABOUT)
    assert seen == [True]
    assert (page.editor is not None) == (choice == Button.Cancel)
    assert (dialog.stack.currentWidget() is page) == (choice == Button.Cancel)
    expected = "编辑过的名字" if choice == Button.Save else "LM Studio"
    assert opened.store.get_provider(opened.key).name == expected
