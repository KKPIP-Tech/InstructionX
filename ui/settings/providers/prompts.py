"""显式保存、离开及删除确认。弹窗中将来自配置的名称按纯文本显示。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QWidget

from core.i18n import tr
from utils.logging_tools import LoggerManager, get_name

Button = QMessageBox.StandardButton


def _prompt(parent: QWidget, message: str, choices: Button) -> QMessageBox:
    """构造本地化按钮，默认选中取消，按回车不会触发删除。"""
    box = QMessageBox(parent)
    box.setWindowTitle(tr("settings", "providers.title"))
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(message)
    box.setIcon(QMessageBox.Icon.Question)
    box.setStandardButtons(choices | Button.Cancel)
    box.setDefaultButton(Button.Cancel)
    box.setEscapeButton(Button.Cancel)
    box.button(Button.Cancel).setText(tr("common", "cancel"))
    return box


def leave_choice(parent: QWidget) -> Button:
    """返回保存、放弃或继续编辑，右上角关闭也保留草稿。"""
    box = _prompt(parent, tr("settings", "providers.leave"), Button.Save | Button.Discard)
    box.button(Button.Cancel).setText(tr("settings", "providers.stay"))
    box.button(Button.Discard).setText(tr("settings", "providers.discard"))
    box.button(Button.Save).setText(tr("common", "save"))
    try:
        return Button(box.exec())
    finally:
        box.deleteLater()


def confirm(parent: QWidget, message: str, action: str) -> bool:
    """只有用户明确点击指定操作才返回 True。"""
    box = _prompt(parent, message, Button.Yes)
    box.button(Button.Yes).setText(action)
    try:
        return box.exec() == Button.Yes
    finally:
        box.deleteLater()


def show_failure(parent: QWidget, message: str, error: Exception | None = None) -> None:
    """显示本地化失败原因。日志只记录操作分类，不回显可能含凭据的异常信息。"""
    reason = type(error).__name__ if error else "CacheWrite"
    LoggerManager().error(get_name(), f"提供商设置操作失败，类别={reason}")
    QMessageBox.warning(parent, tr("settings", "providers.title"), message)
