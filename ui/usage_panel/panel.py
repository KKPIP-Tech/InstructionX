"""LLM 用量查询面板（组装与数据编排）

按用量面板 Demo 的 UI 设计组装：顶部标题、KPI 卡片区（含同比）、
用量趋势面板（UIKit 原生图表引擎日历热力图）、使用历史面板（筛选 + 表格 + 分页）。
数据来自 UsageRecordStore 单例，本模块负责查询编排与各子组件的联动。
"""

from datetime import datetime, timedelta
from typing import Callable, Dict, List, Tuple

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from core.i18n import get_language_manager, tr
from core.llm.types import UsageRecord
from core.llm.usage_record_store import get_usage_record_store
from utils.logging_tools import LoggerManager, get_name
from InstructionX_UIKit import T, set_property
from InstructionX_UIKit.components import Message

from .formatting import fmt_int, fmt_latency, fmt_percent, fmt_tokens
from .history_table import HistoryPanel
from .kpi_card import KpiCard
from .trend_chart import TrendPanel

# 模块级日志器（LoggerManager 为单例）
_logger = LoggerManager()

# ===== 分页与刷新 =====
PAGE_SIZE = 50
INITIAL_REFRESH_DELAY_MS = 100
_FULL_ROW_WIDTH = 1050
_THREE_COLUMN_WIDTH = 650
_SPLIT_TOOLS_WIDTH = 900
_KPI_GAP = 10
_SETTINGS_MARGIN = 22

# ===== KPI 卡片定义：(卡片ID, 标题 i18n 键, get_total_stats 键, 格式化函数) =====
KPI_DEFINITIONS: Tuple[Tuple[str, str, str, Callable[[float], str]], ...] = (
    ("total_requests", "kpi.total_requests", "total_requests", fmt_int),
    ("total_input", "kpi.input_tokens", "total_input_tokens", fmt_tokens),
    ("total_output", "kpi.output_tokens", "total_output_tokens", fmt_tokens),
    ("total_tokens", "kpi.total_tokens", "total_tokens", fmt_tokens),
    ("cache_hit_rate", "kpi.cache_hit_rate", "cache_hit_rate", fmt_percent),
    ("avg_duration", "kpi.avg_duration", "avg_duration_ms", fmt_latency),
)


class UsagePanel(QWidget):
    """LLM 用量查询面板

    可嵌入设置或独立使用。外部只有一层纵向滚动，宽度变化时保留原有控件。
    对外接口与旧版保持一致：``data_refreshed`` 信号与 ``refresh_data()`` 方法。

    Signals:
        data_refreshed: 数据刷新完成后发出
    """

    data_refreshed = Signal()

    def __init__(self, parent=None, *, embedded: bool = False):
        super().__init__(parent)
        self._embedded = embedded
        self._columns = 0
        self._store = None
        self._current_page = 0
        # 当前筛选条件下的总记录数（明细表格为存储层分页，不缓存全量记录）
        self._total_count = 0

        self._init_ui()
        self._connect_signals()
        self._retranslate_ui()
        get_language_manager().language_changed.connect(self._retranslate_ui)
        QTimer.singleShot(INITIAL_REFRESH_DELAY_MS, self, self.refresh_data)

    # ------------------------------------------------------------------ UI

    def _init_ui(self) -> None:
        # 内容区固定高度，整体放入垂直滚动区：窗口缩小时页面上下滚动，
        # 各区块（KPI / 趋势 / 历史）高度保持不变
        scroll_area = QScrollArea(self)
        scroll_area.setObjectName("usageScrollArea")
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(14, 12, 14, 12)
        if self._embedded:
            content.setObjectName("settingsBody")
            content_layout.setContentsMargins(*([_SETTINGS_MARGIN] * 4))
        content_layout.setSpacing(10)

        content_layout.addLayout(self._build_header())
        self._kpi_grid = self._build_kpi_grid(content)
        content_layout.addLayout(self._kpi_grid)

        self._trend_panel = TrendPanel(content)
        content_layout.addWidget(self._trend_panel)

        self._history_panel = HistoryPanel(content)
        content_layout.addWidget(self._history_panel)
        # 固定高度区块之外的剩余空间沉到底部，避免区块被拉高
        content_layout.addStretch()

        scroll_area.setWidget(content)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll_area)
        self._arrange(self.width())

    def _build_header(self) -> QHBoxLayout:
        """顶部标题行（主标题 + 副标题）；文案由 ``_retranslate_ui`` 统一设置"""
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self._title_label = QLabel()
        if self._embedded:
            self._title_label.setObjectName("settingsHeading")
        title_font = QFont()
        title_font.setPixelSize(T("font.title.lg"))
        title_font.setBold(True)
        self._title_label.setFont(title_font)
        self._subtitle_label = QLabel()
        self._subtitle_label.setWordWrap(True)
        set_property(self._subtitle_label, "role", "secondary")
        title_box.addWidget(self._title_label)
        title_box.addWidget(self._subtitle_label)
        header.addLayout(title_box)
        return header

    def _retranslate_ui(self) -> None:
        """按当前语言重设本面板文案（标题行 + 各 KPI 卡片标题）"""
        title = tr("settings", "usage") if self._embedded else tr("usage_panel", "header.title")
        note = tr("settings", "usage.note") if self._embedded else tr("usage_panel", "header.subtitle")
        self._title_label.setText(title)
        self._subtitle_label.setText(note)
        for card_id, title_key, _stats_key, _formatter in KPI_DEFINITIONS:
            self._kpi_cards[card_id].set_title(tr("usage_panel", title_key))

    def _build_kpi_grid(self, parent: QWidget) -> QGridLayout:
        """构造一次卡片，后续只调整布局位置。"""
        grid = QGridLayout()
        grid.setSpacing(_KPI_GAP)
        self._kpi_cards: Dict[str, KpiCard] = {}
        for card_id, title_key, _stats_key, _formatter in KPI_DEFINITIONS:
            card = KpiCard(tr("usage_panel", title_key), parent)
            self._kpi_cards[card_id] = card
        return grid

    def resizeEvent(self, event) -> None:
        """按面板宽度排布，滚动内容本身的最小宽度不会阻止换行。"""
        super().resizeEvent(event)
        self._arrange(event.size().width())

    def _arrange(self, width: int) -> None:
        """宽屏六列、中等三列、窄屏两列，筛选工具栏在空间不足时分行。"""
        columns = len(KPI_DEFINITIONS)
        if width < _FULL_ROW_WIDTH:
            columns = 3 if width >= _THREE_COLUMN_WIDTH else 2
        if self._columns != columns:
            self._columns = columns
            for index, card in enumerate(self._kpi_cards.values()):
                self._kpi_grid.removeWidget(card)
                self._kpi_grid.addWidget(card, *divmod(index, columns))
                self._kpi_grid.setColumnStretch(index, int(index < columns))
        compact = width < _SPLIT_TOOLS_WIDTH
        self._trend_panel.set_compact_tools(compact)
        self._history_panel.set_compact_tools(compact)

    def _connect_signals(self) -> None:
        self._trend_panel.range_applied.connect(self.refresh_data)
        self._trend_panel.metric_changed.connect(self._on_metric_changed)
        self._history_panel.filters_changed.connect(self.refresh_data)
        self._history_panel.refresh_requested.connect(self.refresh_data)
        self._history_panel.prev_page_requested.connect(self._prev_page)
        self._history_panel.next_page_requested.connect(self._next_page)

    # ------------------------------------------------------------- 数据刷新

    def refresh_data(self) -> None:
        """全量刷新：KPI（含同比）、筛选项、趋势图与明细表格"""
        try:
            if self._store is None:
                self._store = get_usage_record_store()
            self._refresh_kpis()
            all_records = self._query_filtered_records()
            self._total_count = len(all_records)
            self._update_filter_options(all_records)
            self._trend_panel.update_series(all_records)
            self._current_page = 0
            self._update_table()
            self.data_refreshed.emit()
        except Exception as e:
            _logger.error(get_name(), f"刷新用量数据失败: {e}")
            Message.warning(self, tr("usage_panel", "error.refresh_data", error=str(e)))

    def _refresh_kpis(self) -> None:
        """刷新 KPI 卡片数值与上一等长周期的同比"""
        start_time, end_time = self._trend_panel.current_range()
        prev_start, prev_end = self._previous_period(start_time, end_time)
        current_stats = self._store.get_total_stats(start_time=start_time, end_time=end_time)
        previous_stats = self._store.get_total_stats(start_time=prev_start, end_time=prev_end)

        for card_id, _title, stats_key, formatter in KPI_DEFINITIONS:
            card = self._kpi_cards[card_id]
            current_value = current_stats.get(stats_key, 0)
            card.set_value(formatter(current_value))
            card.set_delta(current_value, previous_stats.get(stats_key, 0))

    @staticmethod
    def _previous_period(start: datetime, end: datetime) -> Tuple[datetime, datetime]:
        """计算与 [start, end] 等长的前一周期（用于同比）

        Args:
            start: 当前周期起始时间（当天 00:00）
            end: 当前周期结束时间（当天 23:59:59）

        Returns:
            Tuple[datetime, datetime]: 前一周期的 (起始, 结束)
        """
        days = (end.date() - start.date()).days + 1
        prev_end = start - timedelta(microseconds=1)
        prev_start = prev_end - timedelta(days=days) + timedelta(microseconds=1)
        return prev_start, prev_end

    def _query_filtered_records(self) -> List[UsageRecord]:
        """按当前范围与筛选条件查询全量记录（供趋势聚合与总数统计）"""
        start_time, end_time = self._trend_panel.current_range()
        filters = self._history_panel.current_filters()
        return self._store.get_records(
            start_time=start_time,
            end_time=end_time,
            provider=filters["provider"],
            model=filters["model"],
            conversation_id=filters["conversation_id"],
            limit=None,
        )

    def _update_filter_options(self, records: List[UsageRecord]) -> None:
        """根据实际记录动态更新 Provider / Model 下拉选项"""
        self._history_panel.set_provider_options(self._query_providers())
        models = sorted({r.model for r in records if r.model})
        self._history_panel.set_model_options(models)

    def _query_providers(self) -> List[str]:
        """查询当前时间范围内出现过的 Provider 列表

        Returns:
            List[str]: 排序后的 Provider 名称；聚合查询失败时降级为空列表
                （仅显示「全部」），不阻断面板刷新
        """
        try:
            start_time, end_time = self._trend_panel.current_range()
            agg = self._store.aggregate(start_time=start_time, end_time=end_time, group_by="provider")
            return sorted(g["group_key"] for g in agg.get("groups", []) if g.get("group_key"))
        except Exception as e:
            _logger.debug(get_name(), f"查询 Provider 筛选项失败，降级为仅显示「全部」: {e}")
            return []

    # ------------------------------------------------------------- 明细分页

    def _update_table(self) -> None:
        """按当前页从存储层分页查询并交由历史面板渲染（倒序：最新记录在第 1 页）"""
        start_time, end_time = self._trend_panel.current_range()
        filters = self._history_panel.current_filters()
        page_records = self._store.get_records(
            start_time=start_time,
            end_time=end_time,
            provider=filters["provider"],
            model=filters["model"],
            conversation_id=filters["conversation_id"],
            limit=PAGE_SIZE,
            offset=self._current_page * PAGE_SIZE,
            descending=True,
        )
        total_pages = max(1, (self._total_count + PAGE_SIZE - 1) // PAGE_SIZE)
        self._history_panel.update_page(page_records, self._current_page, total_pages, self._total_count)

    def _prev_page(self) -> None:
        if self._current_page > 0:
            self._change_page(self._current_page - 1)

    def _next_page(self) -> None:
        total_pages = max(1, (self._total_count + PAGE_SIZE - 1) // PAGE_SIZE)
        if self._current_page < total_pages - 1:
            self._change_page(self._current_page + 1)

    def _change_page(self, index: int) -> None:
        """仅在读取成功时推进页码，失败后继续显示并允许重试原来的页。"""
        previous = self._current_page
        self._current_page = index
        try:
            self._update_table()
        except Exception as exc:
            self._current_page = previous
            _logger.error(get_name(), f"读取用量明细第 {index + 1} 页失败: {exc}")
            Message.warning(self, tr("usage_panel", "error.refresh_data", error=str(exc)))

    # ------------------------------------------------------------- 事件

    def _on_metric_changed(self) -> None:
        """趋势指标切换：仅重绘图表，不刷新 KPI 与表格"""
        if self._store is None:
            return
        try:
            self._trend_panel.update_series(self._query_filtered_records())
        except Exception as e:
            _logger.error(get_name(), f"刷新用量趋势图失败: {e}")
            Message.warning(self, tr("usage_panel", "error.refresh_trend", error=str(e)))
