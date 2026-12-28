"""只以工作区最后一次成功挂载的页面为命令目标。"""

from dataclasses import dataclass
from functools import partial
from weakref import ReferenceType, ref

from PySide6.QtCore import QEvent, QMetaObject, QObject, Signal, Slot
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from core.commands.registry import CommandRegistry
from core.commands.runner import Target
from core.interfaces import CommandOwner, IPlugin
from ui.work_area.work_area import WorkArea


@dataclass(frozen=True, slots=True)
class Mounted:
    """安装 ID 和代次由注册表核实，根控件不因快捷键持有引用而延迟回收。"""

    owner: CommandOwner
    revision: int
    root: ReferenceType[QWidget]


class WorkspaceMount(QObject):
    """在隐藏、销毁和移交根控件时撤销快照，托盘隐藏整个窗口时保留页面。"""

    changed = Signal()

    def __init__(self, parent: QObject, registry: CommandRegistry) -> None:
        super().__init__(parent)
        self._registry = registry
        self._area: WorkArea | None = None
        self.current: Mounted | None = None
        self._destruction: QMetaObject.Connection | None = None

    def watch(self, area: WorkArea) -> None:
        """工作区 area 创建完成后才接收实际挂载事件。"""
        self._area = area
        area.unmounting.connect(self.clear)
        area.mounted.connect(self._publish)

    @Slot(object, object, int)
    def _publish(self, plugin: IPlugin, root: QWidget, revision: int) -> None:
        """add_widget 及其触发的 showEvent 全部返回后，重新检查布局与加载代次。"""
        owner = self._registry.owner_for(plugin)
        if owner is None or not self._valid(root, revision):
            return
        self.current = Mounted(owner, revision, ref(root))
        root.installEventFilter(self)
        self._destruction = root.destroyed.connect(partial(self._destroyed, self.current))
        self.changed.emit()

    def _valid(self, root: QWidget | None, revision: int) -> bool:
        area = self._area
        return bool(
            area and area.revision == revision and root is not None and isValid(root)
            and not root.isHidden() and not root.isWindow() and root.parentWidget() is area.get_widget()
            and area.work_layout.indexOf(root) >= 0
        )

    def validate(self) -> None:
        """重查生命周期和布局关系，处理移除布局项但未发出隐藏事件的宿主操作。"""
        page = self.current
        if page and (not self._registry.active(page.owner) or not self._valid(page.root(), page.revision)):
            self.clear()

    def root_for(self, target: Target) -> QWidget | None:
        """核对目标的 owner 和挂载版本，返回现有根。绝不再次调用插件的 get_widget。"""
        page = self.current
        if page is None or page.owner != target.owner or page.revision != target.revision:
            return None
        root = page.root()
        return root if self._valid(root, page.revision) else None

    @Slot()
    def clear(self) -> None:
        """撤下旧页监听后再通知观察者。新页即使在 hideEvent 中重入也不受影响。"""
        page, self.current = self.current, None
        if page is not None and (root := page.root()) is not None and isValid(root):
            root.removeEventFilter(self)
        if self._destruction is not None:
            QObject.disconnect(self._destruction)
            self._destruction = None
        self.changed.emit()

    def _destroyed(self, page: Mounted) -> None:
        # 其他 destroyed 监听也能同步挂载新页。只比较旧快照，不读取已析构的包装器。
        if page is self.current and isValid(self):
            self._destruction = None
            self.current = None
            self.changed.emit()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """页面自身隐藏或被移到独立窗口时立即撤销，保留控件本来的事件处理。"""
        if event.type() in (QEvent.Type.Hide, QEvent.Type.ParentChange):
            page = self.current
            if page and watched is page.root() and not self._valid(page.root(), page.revision):
                self.clear()
        return False
