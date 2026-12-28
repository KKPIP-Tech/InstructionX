"""管理工作区布局和插件根控件的生命周期。"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from html import escape
from weakref import WeakKeyDictionary

from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
from shiboken6 import isValid

from core.i18n import get_language_manager, tr
from core.interfaces import IPlugin
from ui.uikit_i18n import bind_plugin_language
from .load_error import PluginLoadError


@dataclass(frozen=True)
class MountRequest:
    """切页前的工作区快照，区分当前请求创建的控件和原有缓存。"""

    revision: int
    existing: frozenset[QWidget]


class WorkArea(QObject):
    """切换页面时保留插件缓存，只回收本工作区实际接管的根控件。"""

    show_skills_requested = Signal()
    unmounting = Signal()
    mounted = Signal(object, object, int)

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.work_area = QWidget(parent)
        self.work_layout = QVBoxLayout(self.work_area)
        self.work_layout.setContentsMargins(0, 0, 0, 0)
        self._roots: WeakKeyDictionary[QWidget, int] = WeakKeyDictionary()
        self._clear_highlight_callback: Callable[[], None] | None = None
        self.revision = 0
        self.work_placeholder = QLabel()
        self.work_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.work_placeholder.setProperty("placeholder", "true")
        self._skills_visible = True
        self._panel_hint = ""
        self._startup_plugin_unavailable = False
        self.work_placeholder.linkActivated.connect(self._restore_skills)
        self.work_layout.addWidget(self.work_placeholder)
        get_language_manager().language_changed.connect(self._retranslate_ui)
        self._retranslate_ui()

    @Slot()
    def _retranslate_ui(self) -> None:
        """占位标签随工作区树一起释放。"""
        if not isValid(self.work_placeholder):
            return
        hint = tr("work_area", "placeholder")
        if not self._skills_visible:
            title = escape(tr("main_window", "menu.edit.show_skills_panel"))
            suffix = f" ({escape(self._panel_hint)})" if self._panel_hint else ""
            hint = f'<a href="show-skills">{title}{suffix}</a>'
        if self._startup_plugin_unavailable:
            reason = escape(tr("work_area", "startup.unavailable"))
            hint = f"{reason}<br>{hint}"
        self.work_placeholder.setText(hint)

    @Slot(str)
    def set_panel_hint(self, shortcut: str) -> None:
        """使用当前键位提示，键位为空时仍可点击恢复链接。"""
        if self._panel_hint != shortcut:
            self._panel_hint = shortcut
            self._retranslate_ui()

    def show_startup_plugin_unavailable(self) -> None:
        """在初始工作区提示默认插件缺失，保留触屏恢复入口，避免弹窗阻断启动。"""
        self._startup_plugin_unavailable = True
        self.work_placeholder.setWordWrap(True)
        self._retranslate_ui()

    @Slot(bool)
    def set_skills_visible(self, visible: bool) -> None:
        """面板收起时在初始空态保留触控入口，不在插件页面加悬浮控件。"""
        self._skills_visible = visible
        self._retranslate_ui()

    @Slot()
    def _restore_skills(self) -> None:
        if not self._skills_visible and self.work_placeholder.isVisible():
            self.show_skills_requested.emit()

    def get_widget(self) -> QWidget:
        """返回可挂载插件的容器。"""
        return self.work_area

    def clear(self, clear_highlight: bool = True, *, retain: Iterable[IPlugin] = ()) -> None:
        """清空布局和已隐藏的根。仅分组变化时由调用方传入仍存活的插件实例。"""
        self.clear_keep_highlight()
        retained = {id(plugin) for plugin in retain}
        for widget, owner in list(self._roots.items()):
            if owner not in retained:
                self._release(widget)
        if clear_highlight and self._clear_highlight_callback is not None:
            self._clear_highlight_callback()

    def clear_keep_highlight(self) -> None:
        """切走时隐藏插件页面，立即废弃错误提示和排队中的旧挂载请求。"""
        self.revision += 1
        revision = self.revision
        self.unmounting.emit()
        # 隐藏旧页会同步执行插件的 hideEvent。若它切换了页面，新布局归新请求所有。
        while self.revision == revision and self.work_layout.count():
            widget = self.work_layout.takeAt(0).widget()
            if isinstance(widget, PluginLoadError):
                widget.retire()
            elif widget is not None:
                widget.hide()

    def plan_mount(self) -> MountRequest:
        """在隐藏旧页前取得下一次清空的请求序号，确保能检测到 hideEvent 重入。"""
        return MountRequest(self.revision + 1, frozenset(self._direct_pages()))

    def is_current(self, request: MountRequest) -> bool:
        """仅本轮清空后且未发生其他切页时，允许请求继续挂载。"""
        return request.revision == self.revision

    def _direct_pages(self) -> set[QWidget]:
        """只枚举工作区直属的普通控件，排除插件另开的对话框和工具窗口。"""
        return {
            child for child in self.work_area.children()
            if isinstance(child, QWidget) and isValid(child) and not child.isWindow()
        }

    def discard_failed(self, request: MountRequest) -> None:
        """仅回收当前失败请求遗留且未被接管的直属页面，保留历史缓存和其他请求。"""
        if not self.is_current(request):
            return
        for widget in self._direct_pages() - request.existing:
            if not self.is_current(request):
                return
            if widget not in self._roots:
                self._release(widget)

    def _release(self, widget: QWidget) -> None:
        """已被插件移交给其他窗口的控件不再由此工作区销毁。"""
        self._roots.pop(widget, None)
        if isValid(widget) and widget.parentWidget() is self.work_area:
            widget.hide()
            widget.deleteLater()

    def remember_root(self, plugin: IPlugin, widget: QWidget) -> None:
        """跟踪实际交付的根，默认无缓存接口返回新实例后才能淘汰上一页。"""
        if not isinstance(widget, QWidget) or not isValid(widget):
            raise ValueError("插件返回的界面控件无效")
        if widget is self.work_area or widget.isAncestorOf(self.work_area):
            raise ValueError("插件不能将工作区或其父级作为插件页面返回")
        owner = id(plugin)
        if getattr(type(plugin), "get_widget", None) is IPlugin.get_widget:
            for old, previous_owner in list(self._roots.items()):
                if previous_owner == owner and widget is not old:
                    self._release(old)
        self._roots[widget] = owner
        bind_plugin_language(widget, getattr(plugin, "plugin_id", None))

    def discard_stale(self, plugin: IPlugin, widget: QWidget | None) -> None:
        """丢弃重入时迟到的根，不影响后一次请求已挂载的控件或外部窗口。"""
        if not isinstance(widget, QWidget) or not isValid(widget) or widget in self._roots:
            return
        if widget.parentWidget() is not self.work_area:
            return
        widget.hide()
        if getattr(type(plugin), "get_widget", None) is IPlugin.get_widget:
            widget.deleteLater()
        else:
            self._roots[widget] = id(plugin)

    def add_widget(self, widget: QWidget) -> None:
        """挂载并显示页面，兼容直接调用该方法的宿主代码。"""
        if not isinstance(widget, PluginLoadError):
            self._roots.setdefault(widget, 0)
        self.work_layout.addWidget(widget)
        widget.show()

    def set_clear_highlight_callback(self, callback: Callable[[], None]) -> None:
        """注册工作区清空时重置技能按钮高亮的回调。"""
        self._clear_highlight_callback = callback
