"""由宿主管理的插件失败提示，防止旧链接在重载后恢复旧实例。"""

from collections.abc import Callable
from html import escape

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import QLabel

from core.i18n import get_language_manager, tr


class PluginLoadError(QLabel):
    """保留旧的 QLabel 接口，重试只在提示仍然挂载时有效。"""

    def __init__(self, name: str, retry: Callable[[], None]) -> None:
        super().__init__()
        self._name = escape(name)
        self._retry: Callable[[], None] | None = retry
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setProperty("error", "true")
        self.linkActivated.connect(self._on_link)
        get_language_manager().language_changed.connect(self._retranslate)
        self._retranslate()

    @Slot()
    def _retranslate(self) -> None:
        """刷新仍在显示的错误提示，插件名按纯文本插入。"""
        self.setText(tr("main_window", "work_area.load_error", name=self._name))
        self.setToolTip(tr("main_window", "work_area.load_error.tooltip"))

    @Slot(str)
    def _on_link(self, link: str) -> None:
        """只响应宿主提供的重试链接。"""
        if self._retry is not None and link == "retry":
            self._retry()

    def retire(self) -> None:
        """立即释放重试闭包，阻止 deleteLater 生效前再次触发。"""
        self._retry = None
        self.hide()
        self.deleteLater()
