"""桌面占用快照的后台查询与 Qt 线程交接，失败不放开已知的保留键。"""

from functools import partial
from pathlib import Path
from weakref import ReferenceType, ref

from PySide6.QtCore import QObject, QStandardPaths, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QKeySequence
from shiboken6 import isValid

from core.commands.linux_keys import Snapshot, desktops, discover
from core.commands.policy import KeyboardPolicy
from ui.shortcuts.codec import PORTABLE, normalize, portable
from utils.logging_tools import LoggerManager, get_name


def _read(receiver: ReferenceType["DesktopKeys"], desktop: str, directory: Path) -> None:
    """后台不读取窗口状态，窗口先行关闭时丢弃结果。"""
    try:
        value = discover(desktop, directory)
    except Exception as error:
        LoggerManager().warning(get_name(), f"读取桌面快捷键失败，类型 {type(error).__name__}")
        value = Snapshot()
    target = receiver()
    if target is None or not isValid(target):
        return
    try:
        target.received.emit(value)
    except RuntimeError:
        if isValid(target):
            LoggerManager().warning(get_name(), "桌面快捷键快照投递失败")


def _occupied(snapshot: Snapshot) -> frozenset[str]:
    """桌面有多段键时保留其入口。Qt 无法表达的媒体键不转换。"""
    keys = set()
    for text in snapshot.bindings:
        sequence = QKeySequence.fromString(text, PORTABLE)
        if sequence.isEmpty():
            continue
        try:
            keys.add(portable(normalize(QKeySequence(sequence[0]))))
        except (TypeError, ValueError, OverflowError):
            continue
    return frozenset(keys)


class DesktopKeys(QObject):
    """仅在受支持的桌面读取键位，单个窗口至多一轮在途，结果只在 GUI 线程发布。"""

    received = Signal(object)
    updated = Signal()

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.pending = False
        self.partial = False
        self.occupied: frozenset[str] = frozenset()
        self.received.connect(self._publish, Qt.ConnectionType.QueuedConnection)

    def check(self, policy: KeyboardPolicy) -> None:
        """首次启动和打开设置时检查，其他平台直接采用平台规则和 Qt 标准键。"""
        if policy.platform != "linux" or self.pending or not desktops(policy.desktop):
            return
        path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericConfigLocation)
        self.pending = True
        self.updated.emit()
        QThreadPool.globalInstance().start(partial(_read, ref(self), policy.desktop, Path(path)))

    @Slot(object)
    def _publish(self, snapshot: Snapshot) -> None:
        """不完整的快照只能增加保护，不能撤销以前确认的系统键。"""
        keys = _occupied(snapshot)
        self.occupied = keys if snapshot.complete else self.occupied | keys
        self.pending = False
        self.partial = not snapshot.complete
        if self.partial:
            LoggerManager().warning(get_name(), "未能完整读取桌面按键，沿用已确认的占用与系统保留规则")
        self.updated.emit()
