"""字体管理对话框

框架字体的管理入口：左栏区分已安装字体、UIKit 内置字体与系统字体，
右栏提供实时预览（示例文本可编辑、字号可调），底部提供安装/卸载操作。
卸载仅对已安装分组可用；预览经 FontManager.get_font 构造，所选家族不可用时
自动回退系统字体并显示实际解析结果。

样式约定：颜色一律实时取 UIKit 令牌 T()，按钮/输入框使用 UIKit 组件
（Button/LineEdit/Message），仅列表与预览卡片等定制结构保留局部 QSS。
"""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Slot
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import T, set_property
from InstructionX_UIKit.components import Button, LineEdit, Message
from InstructionX_UIKit.theme import ThemeManager

from core.font import FontInstallError, FontManager, get_font_manager
from core.i18n import tr
from utils.logging_tools import LoggerManager, get_name

from ui.dialog.llm_settings import feedback
from ui.dialog_geometry import fit_dialog

# 模块级日志器（LoggerManager 为单例）
_logger = LoggerManager()

# i18n 文案分组名
_TR_GROUP = "dialog_font_manager"
_PREFERRED = QSize(920, 620)
_MINIMUM = QSize(860, 560)

# 预览区字号范围（示例文本走 i18n：preview.sample_text）
_PREVIEW_MIN_SIZE = 8
_PREVIEW_MAX_SIZE = 72
_PREVIEW_DEFAULT_SIZE = 24


def _bundled_families() -> set[str]:
    """返回 UIKit 本次成功注册的全部字族和别名，未初始化时返回空集。"""
    # 1.0.5 在应用实例上保存注册 ID。同名字族也可能来自用户或系统，不能按前缀猜测。
    registrations = getattr(QApplication.instance(), "_instructionx_misans_ids", {})
    return {
        family
        for font_id in registrations.values()
        for family in QFontDatabase.applicationFontFamilies(font_id)
    }


class FontManagerDialog(QDialog):
    """字体管理对话框

    职责：用户字体安装/卸载，内置和系统字体只读预览与回退提示。

    在「编辑 → 设置 → 界面设置」点击「管理字体」时创建并调用 exec()。
    """

    def __init__(self, parent=None, font_manager: FontManager = None):
        super().__init__(parent)
        self.setWindowTitle(tr(_TR_GROUP, "title"))
        fit_dialog(self, _PREFERRED, _MINIMUM)
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.Dialog)

        self._font_manager = font_manager or get_font_manager()
        # 只有用户安装的条目可以持有 FontManager 注册表中的卸载 ID。
        self._selected: tuple[str, bool, str] | None = None

        self._empty_hint: QListWidgetItem | None = None
        self._init_ui()
        self._reload_fonts()
        self._refresh_theme()
        ThemeManager.instance().theme_changed.connect(self._refresh_theme)

    @Slot()
    def _refresh_theme(self) -> None:
        """系统外观变化时仅刷新局部配色，保留字体选择、字号和示例文本。"""
        self._header.setStyleSheet(
            f"#fontDialogHeader {{ border-bottom: 1px solid {T('color.border')}; }}")
        self._left_panel.setStyleSheet(
            f"#fontListPanel {{ border-right: 1px solid {T('color.border')}; }}")
        self._bottom_bar.setStyleSheet(
            f"#fontDialogBottomBar {{ border-top: 1px solid {T('color.border')}; }}")
        self._style_preview()
        if self._empty_hint is not None:
            self._empty_hint.setForeground(QColor(T("color.text.tertiary")))

    def _style_preview(self) -> None:
        """应用样式表指定了字号，预览必须用同一优先级声明用户选择的磅值。"""
        size = f"font-size: {self._size_spin.value()}pt;" if self._selected else ""
        style = f"""
            QLabel {{
                {size}
                color: {T('color.text.primary')};
                background-color: {T('color.bg.subtle')};
                border: 1px solid {T('color.border')};
                border-radius: {T('radius.lg')}px;
                padding: 24px;
            }}
        """
        if self._preview_label.styleSheet() != style:
            self._preview_label.setStyleSheet(style)

    # ------------------------------------------------------------------ UI
    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        main_layout.addWidget(self._build_header())

        content = QWidget()
        cl = QHBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self._build_left_panel())
        cl.addWidget(self._build_right_panel(), 1)
        main_layout.addWidget(content)

        main_layout.addWidget(self._build_bottom_bar())

    def _build_header(self) -> QFrame:
        """页头：标题 + 底部分隔线"""
        header = QFrame()
        header.setFixedHeight(52)
        header.setObjectName("fontDialogHeader")
        self._header = header
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 0, 16, 0)

        title = QLabel(tr(_TR_GROUP, "title"))
        title_font = title.font()
        title_font.setPixelSize(T("font.title.sm"))
        title_font.setBold(True)
        title.setFont(title_font)
        hl.addWidget(title)
        hl.addStretch()
        return header

    def _build_left_panel(self) -> QFrame:
        """左栏：搜索框 + 字体列表（已安装 / 系统 两个分组）"""
        left_panel = QFrame()
        left_panel.setFixedWidth(280)
        left_panel.setObjectName("fontListPanel")
        self._left_panel = left_panel
        ll = QVBoxLayout(left_panel)
        ll.setContentsMargins(12, 12, 12, 12)
        ll.setSpacing(10)

        self._search_input = LineEdit(
            placeholder=tr(_TR_GROUP, "search.placeholder"), clearable=True)
        self._search_input.textChanged.connect(self._on_search)
        ll.addWidget(self._search_input)

        self._list_widget = QListWidget()
        self._list_widget.setObjectName("fontList")
        self._list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._list_widget.currentItemChanged.connect(self._on_selection_changed)
        ll.addWidget(self._list_widget, 1)
        return left_panel

    def _build_right_panel(self) -> QWidget:
        """右栏：示例文本编辑 + 字号调节 + 预览区 + 解析结果提示"""
        right_panel = QWidget()
        rl = QVBoxLayout(right_panel)
        rl.setContentsMargins(20, 16, 20, 16)
        rl.setSpacing(12)

        self._sample_input = LineEdit(
            placeholder=tr(_TR_GROUP, "preview.input_placeholder"))
        self._sample_input.setText(tr(_TR_GROUP, "preview.sample_text"))
        self._sample_input.textChanged.connect(self._update_preview)
        rl.addWidget(self._sample_input)

        size_row = QHBoxLayout()
        size_row.addWidget(QLabel(tr(_TR_GROUP, "preview.size_label")))
        self._size_spin = QSpinBox()
        self._size_spin.setRange(_PREVIEW_MIN_SIZE, _PREVIEW_MAX_SIZE)
        self._size_spin.setValue(_PREVIEW_DEFAULT_SIZE)
        self._size_spin.valueChanged.connect(self._update_preview)
        size_row.addWidget(self._size_spin)
        size_row.addStretch()
        rl.addLayout(size_row)

        rl.addWidget(self._build_preview(), 1)

        self._resolve_label = QLabel("")
        self._resolve_label.setWordWrap(True)
        set_property(self._resolve_label, "role", "secondary")
        rl.addWidget(self._resolve_label)
        return right_panel

    def _build_preview(self) -> QScrollArea:
        """把大号字体和长示例限制在可滚动的预览区，始终保留下方操作。"""
        self._preview_label = QLabel(tr(_TR_GROUP, "preview.hint"))
        self._preview_label.setTextFormat(Qt.TextFormat.PlainText)
        self._preview_label.setAlignment(Qt.AlignCenter)
        self._preview_label.setWordWrap(True)
        self._preview_scroll = QScrollArea()
        self._preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._preview_scroll.setWidgetResizable(True)
        self._preview_scroll.setWidget(self._preview_label)
        return self._preview_scroll

    def _build_bottom_bar(self) -> QFrame:
        """底部按钮栏：安装字体... / 卸载 / 关闭（主按钮）"""
        bottom_bar = QFrame()
        bottom_bar.setFixedHeight(52)
        bottom_bar.setObjectName("fontDialogBottomBar")
        self._bottom_bar = bottom_bar
        bl = QHBoxLayout(bottom_bar)
        bl.setContentsMargins(20, 0, 20, 0)
        bl.setSpacing(8)

        install_btn = Button(tr(_TR_GROUP, "button.install"), variant="default")
        install_btn.setCursor(Qt.PointingHandCursor)
        install_btn.clicked.connect(self._on_install)
        bl.addWidget(install_btn)

        self._uninstall_btn = Button(tr(_TR_GROUP, "button.uninstall"), variant="default")
        self._uninstall_btn.setCursor(Qt.PointingHandCursor)
        self._uninstall_btn.setEnabled(False)
        self._uninstall_btn.clicked.connect(self._on_uninstall)
        bl.addWidget(self._uninstall_btn)

        bl.addStretch()
        close_btn = Button(tr("common", "close"), variant="primary")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        bl.addWidget(close_btn, 0, Qt.AlignRight)
        return bottom_bar

    # ------------------------------------------------------------------ 数据
    def _reload_fonts(self) -> None:
        """重建三组字体，保留搜索条件并清除失效选中项。"""
        self._empty_hint = None
        self._list_widget.clear()
        self._on_selection_changed(None, None)
        self._add_group_header(tr(_TR_GROUP, "group.installed"))

        installed = self._font_manager.list_fonts()
        for record in installed:
            self._add_font_item(record.family, record.font_id, installed=True)
        if not installed:
            self._add_hint_item(tr(_TR_GROUP, "list.empty_hint"))

        bundled = _bundled_families()
        if bundled:
            self._add_group_header(tr(_TR_GROUP, "group.bundled"))
            for family in sorted(bundled):
                self._add_font_item(family, "", installed=False)
        self._add_group_header(tr(_TR_GROUP, "group.system"))
        for family in sorted(set(QFontDatabase.families()) - bundled):
            self._add_font_item(family, "", installed=False)
        self._on_search(self._search_input.text())

    def _add_group_header(self, text: str):
        """添加不可选择的分组标题行"""
        item = QListWidgetItem(text)
        item.setFlags(Qt.NoItemFlags)
        header_font = item.font()
        header_font.setBold(True)
        item.setFont(header_font)
        self._list_widget.addItem(item)

    def _add_font_item(self, family: str, font_id: str, installed: bool):
        """添加一个可选中的字体行（UserRole 存家族名与分组标记）"""
        item = QListWidgetItem(family)
        item.setData(Qt.UserRole, (family, installed, font_id))
        self._list_widget.addItem(item)

    def _add_hint_item(self, text: str):
        """添加不可选择的灰色提示行（如空分组占位）"""
        item = QListWidgetItem(text)
        item.setFlags(Qt.NoItemFlags)
        self._empty_hint = item
        item.setForeground(QColor(T("color.text.tertiary")))
        self._list_widget.addItem(item)

    # ------------------------------------------------------------------ 交互
    def _on_search(self, text: str):
        """按家族名过滤列表（分组标题恒显示）"""
        keyword = text.strip().lower()
        for row in range(self._list_widget.count()):
            item = self._list_widget.item(row)
            payload = item.data(Qt.UserRole)
            if payload is None:
                continue  # 分组标题与提示行不过滤
            item.setHidden(bool(keyword) and keyword not in payload[0].lower())

    def _on_selection_changed(self, current: QListWidgetItem | None, _previous):
        """选中变化：更新预览与卸载按钮状态"""
        payload = current.data(Qt.UserRole) if current else None
        self._selected = payload
        self._uninstall_btn.setEnabled(bool(payload and payload[1]))
        self._update_preview()

    def _update_preview(self):
        """按当前选中字体刷新预览；不可用时显示回退结果"""
        self._style_preview()
        if not self._selected:
            self._preview_label.setFont(QApplication.font())
            self._preview_label.setText(tr(_TR_GROUP, "preview.hint"))
            self._resolve_label.setText("")
            return

        family = self._selected[0]
        sample = self._sample_input.text() or tr(_TR_GROUP, "preview.sample_text")
        font = self._font_manager.get_font(
            family, point_size=self._size_spin.value())
        self._preview_label.setFont(font)
        self._preview_label.setText(sample)

        resolved = font.family()
        if resolved == family:
            self._resolve_label.setText(
                tr(_TR_GROUP, "preview.resolved", family=resolved))
        else:
            self._resolve_label.setText(
                tr(_TR_GROUP, "preview.fallback", family=family, resolved=resolved))

    def _on_install(self):
        """选择字体文件并安装；失败弹窗并记日志"""
        paths, _selected_filter = QFileDialog.getOpenFileNames(
            self, tr(_TR_GROUP, "install.dialog_title"), "",
            tr(_TR_GROUP, "install.file_filter"))
        if not paths:
            return

        installed_count = 0
        for path in paths:
            try:
                self._font_manager.install_font(path, source="user")
                installed_count += 1
            except FontInstallError as e:
                _logger.error(get_name(), f"字体安装失败: {path}: {e}")
                Message.warning(
                    self, tr(_TR_GROUP, "message.install_failed",
                             name=Path(path).name, error=e))

        if installed_count:
            feedback.success(
                self, tr(_TR_GROUP, "message.install_success", count=installed_count))
            self._reload_fonts()

    def _on_uninstall(self):
        """卸载当前选中的已安装字体（确认后执行）"""
        if not self._selected or not self._selected[1]:
            return
        family, _installed, font_id = self._selected
        confirmed = feedback.confirm(
            self, tr(_TR_GROUP, "uninstall.title"),
            tr(_TR_GROUP, "uninstall.confirm", family=family))
        if not confirmed:
            return

        if self._font_manager.uninstall_font(font_id):
            feedback.success(self, tr(_TR_GROUP, "uninstall.success", family=family))
        else:
            Message.warning(self, tr(_TR_GROUP, "uninstall.failed", family=family))
        self._reload_fonts()
