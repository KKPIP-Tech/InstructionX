"""真实窗口按逻辑客户区收缩，验证字体预览、组件许可和检查更新的操作可达。"""

import pytest
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog

from core.font import FontManager
from ui import dialog_geometry
from ui.dialog.font_manager_dialog import FontManagerDialog
from ui.dialog.license_dialog import LicenseDialog
from ui.dialog.llm_settings import HealthCheckDialog, ModelEditDialog
from ui.dialog.update_dialog import UpdateDialog
from ui.uikit_theme import apply_uikit_theme

_COMPACT = QSize(752, 512)
_LARGE = QSize(1600, 950)


@pytest.fixture
def compact(settings_host, mocker, monkeypatch):
    """模拟 800×600 可用屏幕扣除原生窗口边框后的客户区，使用真实 Qt 显示。"""
    monkeypatch.setattr(dialog_geometry, "available_dialog_size", lambda dialog: _COMPACT)
    mocker.patch.object(UpdateDialog, "_start_check")
    settings_host.window._open_settings()
    dialog = settings_host.window._settings_dialog
    assert dialog.size() == _COMPACT and dialog.rail.isHidden()
    return dialog


def test_uses_parent_screen_and_preserves_large_layout(qtbot, mocker):
    """选择父窗口所在屏幕，留出边距，大屏保持原先的首选尺寸和下限。"""
    dialog = QDialog()
    qtbot.addWidget(dialog)
    parent = mocker.Mock()
    mocker.patch.object(dialog, "parentWidget", return_value=parent)
    area = parent.screen.return_value.availableGeometry
    area.return_value = QRect(900, 200, 800, 600)
    assert dialog_geometry.available_dialog_size(dialog) == _COMPACT
    area.return_value = QRect(0, 0, 1920, 1080)
    minimum = QSize(860, 560)
    dialog_geometry.fit_dialog(dialog, QSize(920, 620), minimum)
    assert dialog.size() == QSize(920, 620) and dialog.minimumSize() == minimum


@pytest.mark.parametrize("language", ["zh", "en", "fr", "ru"])
def test_small_dialogs_fit_and_keep_access_to_license_actions(compact, qtbot, settings_host, language, qapp):
    """四种语言下，长授权条款与本地化按钮都不会把对话框撑出可用区域。"""
    settings_host.languages.set_language(language)
    licenses = LicenseDialog(compact)
    update = UpdateDialog(compact, task_manager=settings_host.store)
    health = HealthCheckDialog("demo", "Demo", [], compact)
    model = ModelEditDialog(parent=compact)
    for dialog in (update, health, model, licenses):
        qtbot.addWidget(dialog)
        dialog.show()
        qapp.processEvents()
        assert dialog.width() <= _COMPACT.width() and dialog.height() <= _COMPACT.height()
        assert dialog.minimumSizeHint().width() <= _COMPACT.width()
        if dialog is not licenses:
            dialog.close()
    assert licenses._bottom_bar.parentWidget() == licenses
    assert licenses.rect().contains(licenses._bottom_bar.geometry())
    assert licenses._copy_btn.isVisible()
    for item, widget, entry in licenses._all_list_items:
        licenses._list_widget.setCurrentItem(item)
        licenses._on_item_clicked(item)
        qapp.processEvents()
        assert licenses.width() <= _COMPACT.width()
        if entry.get("version"):
            assert widget._ver_label.text() == entry["version"]
            assert widget.rect().contains(widget._ver_label.geometry())
            assert widget._ver_label.geometry().top() < widget._badge.geometry().top()
            assert f"v{entry['version']}" not in licenses._detail_header.text()
    assert licenses._bottom_bar.isVisible()


def test_large_license_keeps_original_two_column_bar(settings_host, monkeypatch, qtbot):
    """正常窗口不将许可操作区挪出右栏。"""
    monkeypatch.setattr(dialog_geometry, "available_dialog_size", lambda dialog: _LARGE)
    dialog = LicenseDialog(settings_host.window)
    qtbot.addWidget(dialog)
    assert dialog.minimumSize() == QSize(900, 600)
    assert dialog.size() == QSize(950, 650)
    assert dialog._bottom_bar.parentWidget() == dialog._right_panel


def test_font_size_changes_actual_rendering_and_does_not_expand_window(compact, qtbot, mocker, qapp):
    """使用 MiSans 真实字体度量，覆盖最大字号、长文本、样式更新和内置只读。"""
    fonts = mocker.Mock(spec=FontManager)
    fonts.list_fonts.return_value = []
    fonts.get_font.side_effect = lambda family, point_size: QFont(family, point_size)
    apply_uikit_theme(qapp, "light")
    dialog = FontManagerDialog(compact, font_manager=fonts)
    qtbot.addWidget(dialog)
    dialog.show()
    listing = dialog._list_widget
    family = listing.findItems("MiSans VF", Qt.MatchFlag.MatchExactly)[0]
    listing.setCurrentItem(family)
    dialog._size_spin.setValue(dialog._size_spin.minimum())
    qapp.processEvents()
    original_height = dialog._preview_label.fontMetrics().height()
    dialog._size_spin.setValue(dialog._size_spin.maximum())
    sample = "<p>" + "测试" * 50 + "</p>"
    dialog._sample_input.setText(sample)
    for mode in ("light", "dark"):
        apply_uikit_theme(qapp, mode)
        qapp.processEvents()
        assert dialog._preview_label.font().family() == family.text()
        assert dialog._preview_label.font().pointSize() == dialog._size_spin.maximum()
        assert dialog._preview_label.fontMetrics().height() > original_height
        assert dialog._preview_label.textFormat() == Qt.TextFormat.PlainText
        assert dialog._preview_label.text() == sample
        assert dialog._preview_scroll.verticalScrollBar().maximum() > 0
        assert not dialog._uninstall_btn.isEnabled()
        assert dialog.size() == _COMPACT
        assert dialog.rect().contains(dialog._bottom_bar.geometry())
