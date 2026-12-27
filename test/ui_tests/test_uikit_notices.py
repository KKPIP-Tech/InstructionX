"""从实际对话框验证声明、组件版本和定时回收。"""

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QLabel
from shiboken6 import isValid

from core.i18n import I18nSettingsStore, LanguageManager, tr
from InstructionX_UIKit import MISANS_NOTICE, T, __version__
from InstructionX_UIKit.theme import ThemeManager
from ui.uikit_theme import apply_uikit_theme
from ui.dialog.about_dialog import AboutDialog
from ui.dialog.license_dialog import LicenseDialog


@pytest.mark.parametrize("code", ["zh", "en", "fr", "ru"])
def test_bundled_font_notice(qtbot, tmp_path, monkeypatch, code):
    """四种语言都能在关于和许可窗口看到字体来源，且可阅读离线授权文件。"""
    monkeypatch.setattr(LanguageManager, "_instance", None)
    manager = LanguageManager(settings_store=I18nSettingsStore(tmp_path / "config"))
    manager.set_language(code)
    about = AboutDialog()
    qtbot.addWidget(about)
    notice = tr("dialog_about", "misans")
    assert notice in [label.text() for label in about.findChildren(QLabel)]
    assert "MiSans" in notice
    if code == "zh":
        assert notice == MISANS_NOTICE
    dialog = LicenseDialog()
    qtbot.addWidget(dialog)
    qtbot.waitUntil(lambda: bool(dialog._all_items))
    entries = {entry["name"]: entry for entry in dialog._all_items}
    dialog._show_detail(entries["MiSans Global"])
    assert notice in dialog._license_text_label.text()
    assert MISANS_NOTICE in dialog._selected_license_text
    assert "https://hyperos.mi.com/font/zh/download/" in dialog._detail_header.text()
    assert entries["InstructionX_UIKit"]["version"] == __version__
    assert entries["PySide6"]["version"] == entries["Qt Canvas Painter"]["version"] == "6.12.0"
    for key in ("InstructionX_UIKit", "Qt Canvas Painter"):
        dialog._show_detail(entries[key])
        assert "GNU GENERAL PUBLIC LICENSE" in dialog._selected_license_text
    for key in ("Iconoir", "Mermaid"):
        dialog._show_detail(entries[key])
        assert "Permission is hereby granted" in dialog._selected_license_text


def test_queued_notice_and_timer_retire_with_window(qapp):
    """关闭先于加载或复制提示回调时，不能向已销毁窗口投递消息。"""
    dialog = LicenseDialog()
    timer = dialog._copy_timer
    timer.start(1)
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(dialog, QEvent.Type.DeferredDelete)
    qapp.processEvents()
    assert not isValid(timer) and not isValid(dialog)


def test_visible_credits_recolor_without_resetting_content(qapp, qtbot):
    """换肤后保留正在阅读的字体条目与正文，标题、列表、正文颜色全部更新。"""
    original = ThemeManager.instance().mode
    try:
        apply_uikit_theme(qapp, "light")
        dialog = LicenseDialog()
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitUntil(lambda: bool(dialog._all_list_items))
        row, card, details = next(
            entry for entry in dialog._all_list_items if entry[-1]["name"] == "MiSans Global"
        )
        dialog._list_widget.setCurrentItem(row)
        dialog._on_item_clicked(row)
        body = dialog._selected_license_text
        for mode in ("dark", "light"):
            apply_uikit_theme(qapp, mode)
            qapp.processEvents()
            assert T("color.text.primary") in dialog._detail_header.text()
            assert T("color.bg.subtle") in dialog._license_text_label.styleSheet()
            assert T("color.primary.subtle") in dialog._list_widget.styleSheet()
            assert T("color.primary") in card._name_label.styleSheet()
            assert row.isSelected() and dialog._selected_license_text == body
            assert MISANS_NOTICE in body and details["name"] in dialog._detail_header.text()
    finally:
        apply_uikit_theme(qapp, original)
