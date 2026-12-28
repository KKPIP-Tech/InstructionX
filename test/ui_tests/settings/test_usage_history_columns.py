"""用量明细表头、长名称和横向滚动的真实布局回归。"""

from datetime import datetime, timezone

import pytest
from PySide6.QtGui import QTextDocument

from core.llm.types import UsageRecord
from ui.usage_panel.history_table import HistoryPanel


def _record(provider="DeepSeek API", model="deepseek-chat"):
    """提供完整的时间戳与样本记录，不依赖磁盘或网络。"""
    return UsageRecord(
        id="sample", timestamp=datetime(2026, 10, 11, 12, 13, 14, tzinfo=timezone.utc),
        conversation_id="", provider=provider, model=model, input_tokens=21, output_tokens=8,
        total_tokens=29, cached_tokens=0, cache_hit=False, is_stream=True, duration_ms=500,
    )


@pytest.fixture
def history(settings_host, qtbot):
    """在实际大小的独立面板上检查表内滚动条，语言与主窗口共用。"""
    panel = HistoryPanel()
    qtbot.addWidget(panel)
    panel.resize(560, panel.height())
    panel.set_compact_tools(True)
    panel.update_page([_record()] * 8, 0, 1, 8)
    panel.show()
    qtbot.waitUntil(lambda: panel._table.horizontalScrollBar().isVisible())
    return panel


@pytest.mark.parametrize("language", ["zh", "en", "fr", "ru"])
def test_history_labels_fit_and_last_column_is_reachable(history, settings_host, qtbot, language):
    """切换语言后按实际表头尺寸排版，滚到底能完整看见最后一列且末行不被遮挡。"""
    settings_host.languages.set_language(language)
    table = history._table
    header = table.horizontalHeader()
    scroll = table.horizontalScrollBar()
    qtbot.waitUntil(lambda: scroll.maximum() == header.length() - table.viewport().width())
    for column in range(table.columnCount()):
        assert header.sectionSize(column) >= header.sectionSizeHint(column)
    for column in range(3):
        assert table.columnWidth(column) >= table.sizeHintForColumn(column)
    scroll.setValue(scroll.maximum())
    last = table.item(table.rowCount() - 1, table.columnCount() - 1)
    qtbot.waitUntil(lambda: table.viewport().rect().contains(table.visualItemRect(last)))
    assert table.verticalScrollBar().maximum() == 0


def test_history_adjusts_height_after_column_resize(history, qtbot):
    """拖宽栏目使横向滚动条出现，或重新缩窄时，面板保持完整显示当前行。"""
    table = history._table
    history.resize(1240, history.height())
    qtbot.waitUntil(lambda: not table.horizontalScrollBar().isVisible())
    before = history.height()
    table.setColumnWidth(1, table.width())
    qtbot.waitUntil(lambda: table.horizontalScrollBar().isVisible() and history.height() > before)
    assert table.verticalScrollBar().maximum() == 0
    table.setColumnWidth(1, 120)
    qtbot.waitUntil(lambda: not table.horizontalScrollBar().isVisible() and history.height() == before)
    assert table.verticalScrollBar().maximum() == 0


def test_history_retranslation_does_not_keep_extra_space(history, settings_host, qtbot):
    """宽屏下换语言后缩回窄屏，末列只保留实际所需的宽度。"""
    table = history._table
    initial = table.horizontalHeader().length()
    history.resize(1240, history.height())
    qtbot.waitUntil(lambda: not table.horizontalScrollBar().isVisible())
    settings_host.languages.set_language("en")
    settings_host.languages.set_language("zh")
    history.resize(560, history.height())
    qtbot.waitUntil(lambda: table.horizontalHeader().length() == initial)


def test_history_full_names_are_literal_and_follow_the_page(history):
    """悬浮提示展示长名称本身，切页后不残留旧值，也不解释名称中的 HTML。"""
    provider = "A&B <b>group</b> " + "Provider" * 20
    model = "long-model-" * 30 + "<img src='ignored'>"
    history.update_page([_record(provider, model)], 0, 2, 2)
    document = QTextDocument()
    for column, expected in enumerate((provider, model), start=1):
        item = history._table.item(0, column)
        document.setHtml(item.toolTip())
        assert document.toPlainText() == item.text() == expected
    history.update_page([_record("next", "")], 1, 2, 2)
    document.setHtml(history._table.item(0, 1).toolTip())
    assert document.toPlainText() == "next"
    document.setHtml(history._table.item(0, 2).toolTip())
    assert document.toPlainText() == ""
