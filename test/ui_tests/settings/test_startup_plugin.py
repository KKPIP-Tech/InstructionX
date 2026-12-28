"""启动插件选择、首次挂载与失败恢复，使用真实 Qt 页面和测试插件。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QLabel

from core.display_preferences import (
    APP_CONFIG_PLUGIN_ID, STARTUP_FULLSCREEN, STARTUP_PLUGIN_ID, STARTUP_SKILLS_VISIBLE,
)
from core.i18n import tr
from core.interfaces.i_data_provider import DataNamespace
from core.plugin.plugin_groups import PluginGroup
from ui.settings import SettingsPage
from ui.work_area.load_error import PluginLoadError


def _plugin(plugin_id, name):
    """只在框架实际调用 get_widget 时构造控件。"""
    return SimpleNamespace(
        plugin_id=plugin_id, plugin_name=name,
        get_widget=Mock(side_effect=lambda parent: QLabel(name, parent)),
    )


def _install(window, official=(), third=(), grouped=()):
    """按真实技能面板的混排协议模拟官方、第三方和折叠组内插件。"""
    manager = window.plugin_manager
    scopes = {
        "official": [("plugin", item) for item in official],
        "thirdparty": [("plugin", item) for item in third],
    }
    if grouped:
        group = PluginGroup("tools", "工具", plugins=[item.plugin_id for item in grouped])
        scopes["thirdparty"].append(("group", group, list(grouped)))
    manager.get_sorted_plugins.side_effect = scopes.__getitem__
    manager.get_official_plugins.return_value = list(official)
    manager.get_thirdparty_plugins.return_value = [*third, *grouped]
    manager.get_all_plugins.return_value = [*official, *third, *grouped]
    window.skills_panel.load_skills_from_manager()


@pytest.fixture
def host(settings_host):
    """记录每次用户保存，读取和语言变化不能额外写入。"""
    values = {}
    store = settings_host.store
    store.get_plugin_data.side_effect = lambda owner, key, namespace, default: values.get(key, default)
    store.set_plugin_data.side_effect = lambda owner, key, value, namespace, notify: values.update({key: value})
    settings_host.values = values
    return settings_host


def _open(window):
    """从设置窗口的分类导航进入启动页。"""
    window._action_settings.trigger()
    dialog = window._settings_dialog
    dialog.buttons.button(dialog.picker.findData(SettingsPage.STARTUP)).click()
    return dialog.stack.currentWidget()


def test_selection_survives_rename_reorder_and_reopen_without_loading_views(host, qtbot):
    """重名的官方与分组插件可区分。只存 ID，预览、重译、重排都不挂载插件。"""
    window = host.window
    left = _plugin("left", "看板")
    right = _plugin("right", "看板")
    _install(window, [left], grouped=[right])
    page = _open(window)
    picker = page.plugin
    assert [picker.itemData(i) for i in range(picker.count())] == ["", "left", "right"]
    assert picker.itemText(1) != picker.itemText(2)
    assert picker.currentData() == "" and picker.isEnabled()
    host.store.set_plugin_data.assert_not_called()
    qtbot.keyClick(picker, Qt.Key.Key_End)
    assert host.values == {STARTUP_PLUGIN_ID: "right"}
    right.plugin_name = "Lobby display"
    host.languages.set_language("en")
    assert picker.currentData() == "right"
    assert picker.currentText() == page.preview.workspace.text() == right.plugin_name
    window._settings_dialog.reject()
    _install(window, [right, left])
    page = _open(window)
    assert page.plugin.currentData() == "right" and page.plugin.currentIndex() == 1
    left.get_widget.assert_not_called()
    right.get_widget.assert_not_called()
    host.store.set_plugin_data.assert_called_once_with(
        APP_CONFIG_PLUGIN_ID, STARTUP_PLUGIN_ID, "right", DataNamespace.PRIVATE, notify=False,
    )
    window._settings_dialog.reject()
    window.show_at_startup()
    qtbot.waitUntil(lambda: window._active_plugin is right)
    right.get_widget.assert_called_once_with(parent=window.work_area.get_widget())
    left.get_widget.assert_not_called()


def test_popup_selects_single_line_names_and_distinguishes_scope_collisions(host, qtbot):
    """实际点击下拉项。换行名转为单行，跨来源重名无需长 ID，同来源仍重名可区分。"""
    first = _plugin("a", "看板")
    second = _plugin("b", "看板")
    third = _plugin("c", "日程\n公告")
    fourth = _plugin("d", "日程 公告")
    _install(host.window, [first], [second, third, fourth])
    page = _open(host.window)
    picker = page.plugin
    assert picker.itemText(1) == f"看板 · {tr('skills_panel', 'tab.official')}"
    assert picker.itemText(2) == f"看板 · {tr('skills_panel', 'tab.thirdparty')}"
    assert picker.itemText(3) != picker.itemText(4) and "\n" not in picker.itemText(3)
    picker.showPopup()
    view = picker.view()
    qtbot.waitUntil(view.isVisible)
    index = picker.model().index(picker.findData("c"), 0)
    rect = view.visualRect(index).intersected(view.viewport().rect())
    assert not rect.isEmpty()
    qtbot.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert host.values == {STARTUP_PLUGIN_ID: "c"}
    assert page.preview.workspace.text() == picker.currentText()
    assert "\n" not in picker.currentText()
    host.store.set_plugin_data.assert_called_once()
    third.get_widget.assert_not_called()


def test_change_and_clear_leave_current_plugin_intact(host, qapp):
    """当前窗口原有内容保持挂载，选择「不自动打开」后，下次启动无默认插件。"""
    window = host.window
    current = _plugin("live", "正在编辑")
    other = _plugin("next", "下次启动")
    _install(window, [current, other])
    window.show_at_startup()
    qapp.processEvents()
    assert window._active_plugin is None
    assert window.skills_panel.activate_plugin("live")
    widget = window.work_area.work_layout.itemAt(0).widget()
    page = _open(window)
    page.plugin.setCurrentIndex(page.plugin.findData("next"))
    assert page.preview.workspace.text() == "下次启动"
    page.plugin.setCurrentIndex(0)
    assert host.values[STARTUP_PLUGIN_ID] == ""
    assert page.preview.workspace.text() == tr("settings", "startup.workspace")
    assert window._active_plugin is current and window.work_area.work_layout.itemAt(0).widget() is widget
    current.get_widget.assert_called_once()
    other.get_widget.assert_not_called()


@pytest.mark.parametrize("initial", ["", "previous", "missing"])
def test_write_failure_restores_saved_id_and_preview(host, mocker, initial):
    """清空、替换已失效插件或首次选择失败，都只尝试一次写入。"""
    host.values[STARTUP_PLUGIN_ID] = initial
    _install(host.window, [_plugin("previous", "之前"), _plugin("next", "之后")])
    page = _open(host.window)
    preview = page.preview.workspace.text()
    alert = mocker.patch("ui.settings.startup.Dialog.info")
    host.store.set_plugin_data.side_effect = OSError("只读")
    page.plugin.setCurrentIndex(page.plugin.findData("" if initial == "previous" else "next"))
    assert page.plugin.currentData() == initial and page.preview.workspace.text() == preview
    assert host.values == {STARTUP_PLUGIN_ID: initial}
    host.store.set_plugin_data.assert_called_once()
    alert.assert_called_once()


def test_no_plugins_allow_clearing_missing_choice(host, qtbot):
    """没有任何插件也能清除已卸载项，恢复空白工作区，禁用空列表。"""
    host.values[STARTUP_PLUGIN_ID] = "gone"
    page = _open(host.window)
    assert page.plugin.isEnabled() and page.plugin.currentData() == "gone"
    assert page.plugin.currentText() == tr("settings", "startup.plugin.missing")
    host.store.set_plugin_data.assert_not_called()
    qtbot.keyClick(page.plugin, Qt.Key.Key_Home)
    assert host.values[STARTUP_PLUGIN_ID] == ""
    assert page.plugin.count() == 1 and page.plugin.currentData() == ""
    assert not page.plugin.isEnabled()
    assert page.plugin.accessibleDescription() == tr("settings", "startup.plugin.empty")


@pytest.mark.parametrize("mode", ["compact", "relaxed"])
def test_grouped_startup_in_fullscreen_locates_button_when_revealed(host, qtbot, qapp, mode):
    """全屏无面板时插件占满窗口。显示后能看到选中按钮，托盘恢复和再次显示不得重开。"""
    window = host.window
    panel = window.skills_panel
    panel.set_display_mode(mode)
    selected = _plugin("selected", "信息发布")
    fillers = [_plugin(f"item-{index}", str(index)) for index in range(60)]
    _install(window, third=fillers, grouped=[selected])
    host.values.update({STARTUP_FULLSCREEN: True, STARTUP_SKILLS_VISIBLE: False, STARTUP_PLUGIN_ID: "selected"})
    window.show_at_startup()
    qtbot.waitUntil(lambda: window._active_plugin is selected)
    assert window.isFullScreen() and panel.isHidden() and window._title_bar.isHidden()
    assert window.work_area.get_widget().size() == window.size()
    assert panel.stacked_widget.currentWidget() is panel.thirdparty_page
    assert panel._group_widgets()[0].is_expanded() and panel._active_button.is_active()
    window._display_actions.full_screen.trigger()
    qtbot.waitUntil(lambda: not window.isFullScreen())
    window.resize(window.minimumSize())
    window._display_actions.skills_visible.trigger()
    viewport = panel._scroll_areas[1].viewport()
    qtbot.waitUntil(lambda: viewport.rect().contains(panel._active_button.mapTo(viewport, QPoint())))
    assert panel._active_button.isVisible()
    window.hide()
    window._restore_from_tray()
    window.show_at_startup()
    qapp.processEvents()
    selected.get_widget.assert_called_once()
    assert window._active_plugin is selected and not window.isFullScreen() and panel.isVisible()
    host.store.set_plugin_data.assert_not_called()


def test_missing_plugin_does_not_fall_back_to_name_or_first_entry(host, qtbot, qapp):
    """找不到 ID 时保留原设置和恢复入口，同名的新插件必须经用户明确选择。"""
    window = host.window
    other = _plugin("other", "gone")
    _install(window, [other])
    host.values.update({STARTUP_PLUGIN_ID: "gone", STARTUP_SKILLS_VISIBLE: False})
    window.show_at_startup()
    placeholder = window.work_area.work_placeholder
    qtbot.waitUntil(lambda: tr("work_area", "startup.unavailable") in placeholder.text())
    assert placeholder.isVisible() and "F12" in placeholder.text()
    assert window._active_plugin is None and window.skills_panel.isHidden()
    other.get_widget.assert_not_called()
    host.languages.set_language("en")
    assert tr("work_area", "startup.unavailable") in placeholder.text()
    placeholder.linkActivated.emit("show-skills")
    qtbot.waitUntil(window.skills_panel.isVisible)
    assert "F12" not in placeholder.text() and host.values[STARTUP_PLUGIN_ID] == "gone"
    assert window.skills_panel.activate_plugin("other")
    qapp.processEvents()
    assert not placeholder.isVisible() and window._active_plugin is other
    host.store.set_plugin_data.assert_not_called()


@pytest.mark.parametrize("event", ["manual", "refresh", "shutdown"])
def test_pending_startup_yields_to_user_reload_or_shutdown(host, qapp, event):
    """在事件循环接收首次自动打开前插入高优先级事件，之后不得覆盖手动操作或打开旧对象。"""
    window = host.window
    selected = _plugin("selected", "自动打开")
    manual = _plugin("manual", "手动打开")
    _install(window, [selected, manual])
    host.values[STARTUP_PLUGIN_ID] = "selected"
    window.show_at_startup()
    if event == "manual":
        assert window.skills_panel.activate_plugin("manual")
    elif event == "refresh":
        _install(window, [manual])
        window._on_plugins_changed()
        assert not window.skills_panel.activate_plugin("selected")
    else:
        window.prepare_shutdown()
    qapp.processEvents()
    assert window._active_plugin is (manual if event == "manual" else None)
    selected.get_widget.assert_not_called()
    host.store.set_plugin_data.assert_not_called()


def test_failed_startup_plugin_uses_regular_retry(host, qtbot):
    """界面创建异常沿用工作区错误页，重试成功后保持原偏好和高亮。"""
    window = host.window
    selected = _plugin("retry", "告警看板")
    selected.get_widget.side_effect = RuntimeError("初始化失败")
    _install(window, [selected])
    host.values[STARTUP_PLUGIN_ID] = "retry"
    window.show_at_startup()
    layout = window.work_area.work_layout
    qtbot.waitUntil(lambda: isinstance(layout.itemAt(0).widget(), PluginLoadError))
    assert window._active_plugin is None
    selected.get_widget.side_effect = lambda parent: QLabel("恢复", parent)
    layout.itemAt(0).widget().linkActivated.emit("retry")
    assert window._active_plugin is selected and window.skills_panel._active_button.is_active()
    assert selected.get_widget.call_count == 2 and layout.itemAt(0).widget().text() == "恢复"
    host.store.set_plugin_data.assert_not_called()
