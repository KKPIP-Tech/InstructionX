"""只针对设置页的一份独立草稿执行逐模型检查。"""

from threading import Event

from PySide6.QtCore import QObject, QRunnable, Signal

from core.llm.config import ProviderConfig
from core.llm.model_draft import ModelEntry
from core.llm.provider_probe import probe_model


class _Results(QObject):
    """由任务维持生命周期，窗口关闭后自动断开投递通道。"""

    progress = Signal(int, int, str, object)
    finished = Signal()


class SnapshotChecks(QRunnable):
    """逐项访问经确认的模型，在检查项之间响应取消，不占用界面线程。"""

    def __init__(self, instance_id: str, snapshot: ProviderConfig, entries: list[ModelEntry]):
        super().__init__()
        self._instance_id = instance_id
        self._snapshot = snapshot
        self._entries = entries
        self.results = _Results()
        self.cancelled = Event()

    def run(self) -> None:
        """读取固定快照，只回传检查结果，不修改模型或访问全局服务。"""
        try:
            for index, entry in enumerate(self._entries):
                if self.cancelled.is_set():
                    return
                result = probe_model(self._instance_id, self._snapshot, entry)
                if not self.cancelled.is_set():
                    self.results.progress.emit(index, len(self._entries), entry["id"], result)
        finally:
            self.results.finished.emit()
