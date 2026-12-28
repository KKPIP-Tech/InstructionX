"""在设置窗口验证用量统计、空结果、切页与查询错误。"""

from datetime import datetime, timedelta, timezone

import pytest
from PySide6.QtWidgets import QScrollArea

from core.llm.types import UsageRecord
from core.llm.usage_record_store import UsageRecordStore
from ui.settings import SettingsPage
from ui.usage_panel import UsagePanel
from ui.usage_panel.panel import PAGE_SIZE
from ui.usage_panel.trend_chart import CUSTOM_RANGE_INDEX


@pytest.fixture
def usage_store(tmp_path, mocker):
    """独立写入两组样本，第一组比一页多一条，第二组的名称与「全部」同名。"""
    store = UsageRecordStore(tmp_path)
    now = datetime.now(timezone.utc)
    for index in range(PAGE_SIZE + 2):
        first_group = index <= PAGE_SIZE
        store.record(UsageRecord(
            id=str(index), timestamp=now - timedelta(hours=index), conversation_id="sample",
            provider="A" if first_group else "全部", model="model-a" if first_group else "model-b",
            input_tokens=30, output_tokens=10, total_tokens=40, cached_tokens=0, cache_hit=False,
            is_stream=False, duration_ms=64,
        ))
    return mocker.patch("ui.usage_panel.panel.get_usage_record_store", return_value=store)


def _navigate_to_usage(window):
    """通过设置入口和分类按钮打开用量查询。"""
    window._action_settings.trigger()
    dialog = window._settings_dialog
    dialog.buttons.button(dialog.picker.findData(SettingsPage.USAGE)).click()
    return dialog.stack.currentWidget()


def _open(window, qtbot):
    """等候实际查询完成再读取用量面板。"""
    panel = _navigate_to_usage(window)
    assert isinstance(panel, UsagePanel)
    qtbot.waitUntil(lambda: panel._total_count == PAGE_SIZE + 2)
    return panel


def test_usage_is_lazy_and_retains_page_and_filters(settings_host, qtbot, usage_store):
    """切换设置分类不重新查询，保留模型、分页和指标选择。"""
    window = settings_host.window
    window._action_settings.trigger()
    dialog = window._settings_dialog
    assert not dialog.findChildren(UsagePanel)
    usage_store.assert_not_called()
    panel = _open(window, qtbot)
    details = panel._history_panel
    details._provider_combo.setCurrentIndex(details._provider_combo.findData("A"))
    assert panel._total_count == PAGE_SIZE + 1
    assert panel._kpi_cards["total_requests"]._value_label.text() == str(PAGE_SIZE + 2)
    panel._trend_panel._metric_combo.setCurrentIndex(1)
    details._next_btn.click()
    assert panel._current_page == 1 and details._table.rowCount() == 1
    dialog.select_page(SettingsPage.APPEARANCE)
    settings_host.languages.set_language("en")
    dialog.select_page(SettingsPage.USAGE)
    assert dialog.stack.currentWidget() is panel
    assert details.current_filters()["provider"] == "A"
    assert panel._current_page == 1 and details._table.rowCount() == 1
    assert panel._trend_panel._metric_combo.currentIndex() == 1
    usage_store.assert_called_once()


def test_zero_matches_keep_identical_trend_and_history_filters(settings_host, qtbot, usage_store):
    """无匹配时不能清空模型导致明细重新出现，同名「全部」必须按真实供应商识别。"""
    panel = _open(settings_host.window, qtbot)
    history = panel._history_panel
    history._model_combo.setCurrentIndex(history._model_combo.findData("model-a"))
    history._provider_combo.setCurrentIndex(history._provider_combo.findData("全部"))
    assert history.current_filters() == {
        "provider": "全部", "model": "model-a", "conversation_id": None,
    }
    assert panel._total_count == 0
    assert history._table.rowCount() == 0 and history._empty.isVisible()
    assert not history._next_btn.isEnabled() and not history._prev_btn.isEnabled()
    history._model_combo.setCurrentIndex(0)
    assert panel._total_count == history._table.rowCount() == 1
    assert history._table.item(0, 2).text() == "model-b"
    history._conv_id_input.setText("no result")
    history._refresh_btn.click()
    assert history._table.rowCount() == 0


@pytest.mark.parametrize(("width", "language", "columns"), [
    (550, "fr", 2), (620, "ru", 2), (1000, "zh", 3), (1320, "en", 6),
])
def test_usage_fits_viewport(settings_host, qtbot, usage_store, width, language, columns):
    """在窄屏和长翻译下日期、筛选和分页按钮均可操作，只允许表格内横向滚动。"""
    window = settings_host.window
    settings_host.languages.set_language(language)
    panel = _open(window, qtbot)
    window._settings_dialog.resize(width, 535)
    trend, history = panel._trend_panel, panel._history_panel
    trend._range_combo.setCurrentIndex(CUSTOM_RANGE_INDEX)
    scroll = panel.findChild(QScrollArea, "usageScrollArea")
    qtbot.waitUntil(lambda: panel._columns == columns and scroll.horizontalScrollBar().maximum() == 0)
    assert scroll.widget().width() <= scroll.viewport().width()
    for child in (trend._apply_btn, trend._metric_combo, history._refresh_btn, history._next_btn):
        point = child.mapTo(scroll.widget(), child.rect().topRight())
        assert child.isVisible() and point.x() < scroll.viewport().width()
    assert history._table.rowCount() == PAGE_SIZE


def test_store_unavailable_then_retry(settings_host, qtbot, usage_store, mocker):
    """首次打开存储失败时应提示，修复后点击刷新即可显示数据。"""
    alert = mocker.patch("ui.usage_panel.panel.Message.warning")
    usage_store.side_effect = [OSError("暂时不可用"), usage_store.return_value]
    window = settings_host.window
    panel = _navigate_to_usage(window)
    qtbot.waitUntil(lambda: alert.call_count == 1)
    assert not panel._history_panel._empty.isVisible()
    panel._history_panel._refresh_btn.click()
    assert panel._total_count == PAGE_SIZE + 2


def test_paging_failure_keeps_previous_page(settings_host, qtbot, usage_store, mocker):
    """翻页遇到存储故障时保留原页，恢复后下一次点击仍读取第二页。"""
    panel = _open(settings_host.window, qtbot)
    history = panel._history_panel
    alert = mocker.patch("ui.usage_panel.panel.Message.warning")
    query = mocker.patch.object(panel._store, "get_records", side_effect=OSError("暂时不可读"))
    history._next_btn.click()
    alert.assert_called_once()
    assert panel._current_page == 0 and history._table.rowCount() == PAGE_SIZE
    mocker.stop(query)
    history._next_btn.click()
    assert panel._current_page == 1 and history._table.rowCount() == 2
