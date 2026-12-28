"""显式保存、离开及删除确认。弹窗中将来自配置的名称按纯文本显示。"""

from PySide6.QtWidgets import QMessageBox, QWidget

from core.i18n import tr
from utils.logging_tools import LoggerManager, get_name

from .. import prompts

Button = prompts.Button


def leave_choice(parent: QWidget) -> Button:
    """显示提供商编辑器的保存选择。"""
    return prompts.leave_choice(parent, tr("settings", "providers.title"), tr("settings", "providers.leave"))


def confirm(parent: QWidget, message: str, action: str) -> bool:
    """使用提供商标题确认敏感操作。"""
    return prompts.confirm(parent, tr("settings", "providers.title"), message, action)


def show_failure(parent: QWidget, message: str, error: Exception | None = None) -> None:
    """显示本地化失败原因。日志只记录操作分类，不回显可能含凭据的异常信息。"""
    reason = type(error).__name__ if error else "CacheWrite"
    LoggerManager().error(get_name(), f"提供商设置操作失败，类别={reason}")
    QMessageBox.warning(parent, tr("settings", "providers.title"), message)
