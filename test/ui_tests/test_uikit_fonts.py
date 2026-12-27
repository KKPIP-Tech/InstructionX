"""内置字族、系统字族和用户安装记录的卸载边界。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase

from core.font import FontManager
from core.i18n import tr
from InstructionX_UIKit import T
from InstructionX_UIKit.theme import ThemeManager
from ui.uikit_theme import apply_uikit_theme
from InstructionX_UIKit._misans import FAMILIES, register_fonts
from ui.dialog.font_manager_dialog import FontManagerDialog, _bundled_families, feedback


@pytest.fixture
def manager():
    """模拟注册表，不写入用户字体目录。"""
    fonts = Mock(spec=FontManager)
    fonts.list_fonts.return_value = []
    fonts.get_font.side_effect = lambda family, point_size: QFont(family, point_size)
    return fonts


def _items(dialog):
    """返回所有字体行，过滤分组标题与提示。"""
    listing = dialog._list_widget
    return [listing.item(i) for i in range(listing.count()) if listing.item(i).data(Qt.UserRole)]


def test_bundled_families_are_preview_only(qapp, qtbot, manager):
    """同一应用注册一次，内置字体和别名只列一次，选择后可预览且不能卸载。"""
    register_fonts(qapp)
    registrations = dict(qapp._instructionx_misans_ids)
    register_fonts(qapp)
    assert registrations == qapp._instructionx_misans_ids
    assert set(registrations) == set(FAMILIES) and len(set(registrations.values())) == 13
    aliases = _bundled_families()
    assert all(QFontDatabase.applicationFontFamilies(index) for index in registrations.values())
    assert set(FAMILIES) <= aliases
    dialog = FontManagerDialog(font_manager=manager)
    qtbot.addWidget(dialog)
    items = [item for item in _items(dialog) if item.text() in aliases]
    assert len(items) == len(aliases)
    title = tr("dialog_font_manager", "group.bundled")
    assert len(dialog._list_widget.findItems(title, Qt.MatchFlag.MatchExactly)) == 1
    dialog._list_widget.setCurrentItem(items[0])
    assert not dialog._uninstall_btn.isEnabled()
    assert dialog._preview_label.font().family() == items[0].text()
    dialog._on_uninstall()
    manager.uninstall_font.assert_not_called()


def test_user_record_with_same_name_is_independent(qapp, qtbot, manager, monkeypatch):
    """已安装同名记录只按自身 ID 卸载，筛选条件保留且失效选中项不会重用。"""
    register_fonts(qapp)
    family = FAMILIES[0]
    manager.list_fonts.side_effect = [[SimpleNamespace(family=family, font_id="owned")], []]
    monkeypatch.setattr(feedback, "confirm", lambda *_: True)
    monkeypatch.setattr(feedback, "success", lambda *_: None)
    dialog = FontManagerDialog(font_manager=manager)
    qtbot.addWidget(dialog)
    dialog._search_input.setText(family)
    user, bundled = [item for item in _items(dialog) if item.text() == family]
    dialog._list_widget.setCurrentItem(bundled)
    assert not dialog._uninstall_btn.isEnabled()
    dialog._list_widget.setCurrentItem(user)
    assert dialog._uninstall_btn.isEnabled()
    dialog._on_uninstall()
    manager.uninstall_font.assert_called_once_with("owned")
    assert dialog._selected is None and not dialog._uninstall_btn.isEnabled()
    assert family in _bundled_families()
    assert [item.text() for item in _items(dialog) if item.text() == family] == [family]
    assert all(item.isHidden() or family in item.text() for item in _items(dialog))


def test_no_registration_does_not_guess_names(qapp, monkeypatch):
    """尚未初始化或资源缺失时，不通过字符串前缀伪造内置字族。"""
    monkeypatch.setattr(qapp, "_instructionx_misans_ids", {}, raising=False)
    assert not _bundled_families()


def test_live_font_preview_follows_theme_without_losing_selection(qapp, qtbot, manager):
    """换肤时预览卡片和空列表提示同步变色，搜索、选中项和只读状态不变。"""
    original = ThemeManager.instance().mode
    try:
        apply_uikit_theme(qapp, "light")
        dialog = FontManagerDialog(font_manager=manager)
        qtbot.addWidget(dialog)
        dialog.show()
        dialog._search_input.setText("MiSans")
        listing = dialog._list_widget
        item = next(row for row in _items(dialog) if row.text() == "MiSans VF")
        hint = listing.findItems(tr("dialog_font_manager", "list.empty_hint"), Qt.MatchFlag.MatchExactly)[0]
        listing.setCurrentItem(item)
        for mode in ("dark", "light"):
            apply_uikit_theme(qapp, mode)
            qapp.processEvents()
            assert T("color.bg.subtle") in dialog._preview_label.styleSheet()
            assert hint.foreground().color().name() == T("color.text.tertiary").lower()
            assert dialog._search_input.text() == "MiSans" and listing.currentItem() is item
            assert dialog._preview_label.font().family() == "MiSans VF"
            assert not dialog._uninstall_btn.isEnabled()
    finally:
        apply_uikit_theme(qapp, original)
