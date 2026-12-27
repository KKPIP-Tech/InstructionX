"""以真实日期、图元与 Tooltip 校验跨年热力图和流式回退。"""

from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

from PySide6.QtCore import QDate

from ui.usage_panel.formatting import local_tz
from ui.usage_panel.trend_chart import CUSTOM_RANGE_INDEX, TrendPanel


_START = date(2025, 11, 30)
_END = date(2026, 2, 28)
_DAYS = (_END - _START).days + 1
_JANUARY = date(2026, 1, 1)


def _record(day):
    """隔离真实用量存储，按本地正午构造 UTC 记录。"""
    timestamp = datetime.combine(day, time(12), tzinfo=local_tz()).astimezone(timezone.utc)
    return SimpleNamespace(timestamp=timestamp, input_tokens=7, output_tokens=3)


def _cells(panel):
    """刷新布局并核对每个日期的位置、命中数据和显示标签。"""
    chart = panel._chart
    chart._layout_all(force=True)
    renderer = chart.series_renderers[0]
    cells = renderer._cells
    assert len(cells) == _DAYS == 91
    for i, cell in enumerate(cells):
        day = (_START + timedelta(days=i)).isoformat()
        assert cell["label"] == day
        point = cell["rect"].center()
        hit = renderer.hit_test(point)
        assert hit is not None and hit["series"] == "" and hit["value"] == cell["value"]
        chart._tooltip_item(point)
        assert chart.tooltip.active and chart.tooltip._lines[0][1] == day
    return {cell["label"]: cell["value"] for cell in cells}


def _panel(qtbot):
    """倒序设置自定义日期，校验 UI 归一化。"""
    panel = TrendPanel()
    qtbot.addWidget(panel)
    panel.resize(1160, 360)
    panel._range_combo.setCurrentIndex(CUSTOM_RANGE_INDEX)
    panel._start_edit.setDate(QDate(_END))
    panel._end_edit.setDate(QDate(_START))
    assert tuple(dt.date() for dt in panel.current_range()) == (_START, _END)
    return panel


def test_cross_year_dates_and_stream_fallback(qtbot, monkeypatch):
    """边界日、零值、重复记录、换指标、增量拒绝后的回退与空数据。"""
    panel = _panel(qtbot)
    data = [_record(day) for day in (_START, _JANUARY, _END, _END + timedelta(days=1))]
    panel.update_series(data)
    chart = panel._chart
    renderer = chart.series_renderers[0]
    hits = _cells(panel)
    assert sum(hits.values()) == 3 and hits[_END.isoformat()] == 1
    panel.update_series(data + [_record(_JANUARY)])
    assert chart.series_renderers[0] is renderer
    assert _cells(panel)[_JANUARY.isoformat()] == 2
    panel._metric_combo.setCurrentIndex(1)
    panel.update_series(data)
    assert chart.series_renderers[0] is not renderer
    assert sum(_cells(panel).values()) == 21
    monkeypatch.setattr(chart, "set_stream_data", lambda *_args, **_kwargs: False)
    panel.update_series([])
    assert not any(_cells(panel).values())
    panel._metric_combo.setCurrentIndex(2)
    panel.update_series(data)
    assert sum(_cells(panel).values()) == 9
    panel._start_edit.setDate(QDate(_START))
    panel.update_series(data)
    assert panel._last_status == (_START.isoformat(), _START.isoformat(), 1)
    chart._layout_all(force=True)
    assert len(chart.series_renderers[0]._cells) == 1
