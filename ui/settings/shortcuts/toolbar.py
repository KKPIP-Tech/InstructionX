"""固定在列表上方的查找、范围筛选、连续键等待和录制工具。"""

from PySide6.QtCore import QSignalBlocker, Signal, Slot
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from InstructionX_UIKit.components import ComboBox, LineEdit
from core.commands.bindings import Sequence
from core.commands.preferences import WAIT_OPTIONS
from core.i18n import tr
from ui.shortcuts.codec import native
from ..common import PAGE_MARGIN, PAGE_SPACING, action_button
from ..compact_name import CompactName
from .entries import Filter
from .recorder import Recorder


class Toolbar(QWidget):
    """用相同位置显示查找和录制。录制的结果可以用于反查或提交给草稿。"""

    changed = Signal()
    lookup = Signal()
    duration = Signal(int)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.key: Sequence | None = None
        self.title = CompactName("", self)
        self.title.setObjectName("settingsHeading")
        self.wait = ComboBox(parent=self)
        self.wait.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.wait.activated.connect(self._duration)
        self._stack = QStackedWidget(self)
        self._build_search()
        self.recorder = Recorder(self)
        self._stack.addWidget(self.recorder)
        header = QHBoxLayout()
        header.addWidget(self.title, 1)
        header.addWidget(self.wait)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN, PAGE_SPACING)
        layout.setSpacing(PAGE_SPACING)
        layout.addLayout(header)
        layout.addWidget(self._stack)

    def _build_search(self) -> None:
        self._normal = QWidget(self)
        row = QHBoxLayout(self._normal)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(PAGE_SPACING)
        self.search = LineEdit(clearable=True, size="lg", parent=self)
        self.search.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.search.setMinimumWidth(0)
        self.search.textChanged.connect(self._search)
        self.filter = ComboBox(size="lg", parent=self)
        self.filter.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.filter.currentIndexChanged.connect(self._filter_changed)
        self.find = action_button(self)
        self.find.clicked.connect(self.lookup)
        row.addWidget(self.search, 1)
        row.addWidget(self.filter)
        row.addWidget(self.find)
        self._stack.addWidget(self._normal)

    @Slot()
    def _filter_changed(self) -> None:
        self.changed.emit()

    @Slot(int)
    def _duration(self, index: int) -> None:
        self.duration.emit(self.wait.itemData(index))

    @Slot()
    def _search(self) -> None:
        self.key = None
        self.changed.emit()

    def set_key(self, key: Sequence) -> None:
        """实按反查不限原来的文字或分组，也包含有同样前缀的连续键。"""
        self.key = key
        with QSignalBlocker(self.search), QSignalBlocker(self.filter):
            self.search.setText(native(key))
            self.filter.setCurrentIndex(0)
        self.changed.emit()

    def begin(self, title: str) -> None:
        """开始单次录制并将焦点交给捕获控件。"""
        self.title.set_name(title)
        self.wait.hide()
        self._stack.setCurrentWidget(self.recorder)
        self.recorder.start()

    def end(self) -> None:
        """清理录制结果，恢复搜索和等待设置。"""
        self.recorder.clear()
        self._stack.setCurrentWidget(self._normal)
        self.title.set_name(tr("shortcuts", "title"))
        self.wait.show()

    def retranslate_ui(self, wait_ms: int) -> None:
        """保留用户选择的过滤范围与已录首段。"""
        self.search.setPlaceholderText(tr("shortcuts", "search"))
        self.search.setAccessibleName(self.search.placeholderText())
        self.find.setText(tr("shortcuts", "lookup"))
        self.filter.setAccessibleName(tr("shortcuts", "filter"))
        group = self.filter.currentIndex()
        with QSignalBlocker(self.filter), QSignalBlocker(self.wait):
            self.filter.clear()
            for value in Filter:
                self.filter.addItem(tr("shortcuts", f"filter.{value.value}"), value.value)
            self.filter.setCurrentIndex(max(0, group))
            self.wait.clear()
            for value in WAIT_OPTIONS:
                self.wait.addItem(tr("shortcuts", f"wait.{value}"), value)
            self.wait.setCurrentIndex(WAIT_OPTIONS.index(wait_ms))
        self.wait.setAccessibleName(tr("shortcuts", "wait"))
        self.wait.setToolTip(self.wait.accessibleName())
        if self._stack.currentWidget() == self._normal:
            self.title.set_name(tr("shortcuts", "title"))
        self.recorder.retranslate_ui()
