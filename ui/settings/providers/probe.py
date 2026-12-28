"""设置页的后台模型请求。任务只持有独立配置，不持有编辑器或共享连接。"""

from enum import Enum, auto
from threading import Event

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal, Slot

from core.llm.config import ProviderConfig
from core.llm.provider_probe import ProbeResult, probe_models


class ProbeAction(Enum):
    """相同接口分别用于只读检测、暂存模型与手动同步。"""

    CHECK = auto()
    FETCH = auto()
    SYNC = auto()


class _Reply(QObject):
    """由工作项保活的投递通道，接收方销毁时 Qt 自动断开连接。"""

    finished = Signal(int, object, object)


class _Request(QRunnable):
    """执行一次具有超时上限的查询，取消后不再投递结果。"""

    def __init__(self, generation: int, action: ProbeAction, instance: str, config: ProviderConfig):
        super().__init__()
        self.generation = generation
        self.action = action
        self.instance = instance
        self.config = config
        self.aborted = Event()
        self.reply = _Reply()

    def run(self) -> None:
        """在线程池中调用同步接口，退出或切换后的请求没有配置写权限。"""
        if self.aborted.is_set():
            return
        result = probe_models(self.instance, self.config)
        if not self.aborted.is_set():
            self.reply.finished.emit(self.generation, self.action, result)


class ModelProbe(QObject):
    """按编辑代次过滤回包，避免覆盖用户切换后的地址或凭据。"""

    completed = Signal(object, object)

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self._generation = 0
        self._abort: Event | None = None

    @property
    def busy(self) -> bool:
        """是否有等待本页处理的请求。"""
        return self._abort is not None

    def start(self, action: ProbeAction, instance_id: str, config: ProviderConfig) -> None:
        """提交操作、实例标识及已校验的配置快照，先前结果全部作废。"""
        self.cancel()
        job = _Request(self._generation, action, instance_id, config)
        job.reply.finished.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        self._abort = job.aborted
        QThreadPool.globalInstance().start(job)

    def cancel(self) -> None:
        """停止等待，不阻塞 UI。即使已有回包入队，也会在主线程再次检查。"""
        self._generation += 1
        if self._abort:
            self._abort.set()
            self._abort = None

    @Slot(int, object, object)
    def _finished(self, generation: int, action: ProbeAction, result: ProbeResult) -> None:
        if generation == self._generation and self.busy:
            self._abort = None
            self.completed.emit(action, result)
