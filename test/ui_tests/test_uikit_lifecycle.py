"""UIKit 主题与回收契约。"""

import gc
import weakref

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QTableWidgetItem

from InstructionX_UIKit import T
from InstructionX_UIKit.theme import ThemeManager
from ui.dialog.llm_settings.theme import apply_dialog_theme
from ui.uikit_theme import apply_uikit_theme
from ui.usage_panel.history_table import CACHE_HIT_COLUMN, HistoryPanel
from ui.usage_panel.kpi_card import KpiCard
from ui.usage_panel.trend_chart import TrendPanel


def test_destroyed_dialog_leaves_no_python_owner(qapp):
    """重复换肤只订阅一次，销毁后没有信号闭包持有旧窗口。"""
    apply_uikit_theme(qapp, "light")
    manager = ThemeManager.instance()
    signal = "2theme_changed(QString)"
    before = manager.receivers(signal)
    refs = []
    for _ in range(5):
        dialog = QDialog()
        apply_dialog_theme(dialog)
        apply_dialog_theme(dialog)
        assert manager.receivers(signal) == before + 1
        refs.append(weakref.ref(dialog))
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        del dialog
        gc.collect()
    assert not any(ref() is not None for ref in refs)
    assert manager.receivers(signal) == before


def test_open_usage_panels_restyle_without_reset(qapp, qtbot):
    """换肤须重绘可见卡片和命中颜色，不得重置数据或分页。"""
    apply_uikit_theme(qapp, "light")
    trend, card, history = TrendPanel(), KpiCard("样本"), HistoryPanel()
    for widget in (trend, card, history):
        qtbot.addWidget(widget)
    card.set_value("435")
    card.set_delta(435, 420)
    history._table.setRowCount(1)
    item = QTableWidgetItem("示例")
    item.setForeground(QColor(T("color.success")))
    history._table.setItem(0, CACHE_HIT_COLUMN, item)
    try:
        apply_uikit_theme(qapp, "dark")
        for widget in (trend, card, history):
            assert T("color.bg.elevated") in widget.styleSheet()
        assert T("color.success") in card._delta_label.styleSheet()
        assert card._value_label.text() == "435"
        assert history._table.item(0, CACHE_HIT_COLUMN) is item
        assert item.foreground().color() == QColor(T("color.success"))
    finally:
        apply_uikit_theme(qapp, "light")
