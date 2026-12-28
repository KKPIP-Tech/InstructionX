"""设置页的离开与确认对话框，始终以纯文本显示外部名称。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QWidget

from core.i18n import tr

Button = QMessageBox.StandardButton


def _prompt(parent: QWidget, title: str, message: str, choices: Button) -> QMessageBox:
    """构造本地化按钮，默认选中取消，按回车不会触发删除。"""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(message)
    box.setIcon(QMessageBox.Icon.Question)
    box.setStandardButtons(choices | Button.Cancel)
    box.setDefaultButton(Button.Cancel)
    box.setEscapeButton(Button.Cancel)
    box.button(Button.Cancel).setText(tr("common", "cancel"))
    return box


def leave_choice(parent: QWidget, title: str, message: str) -> Button:
    """返回保存、放弃或继续编辑，右上角关闭也保留草稿。"""
    box = _prompt(parent, title, message, Button.Save | Button.Discard)
    box.button(Button.Cancel).setText(tr("settings", "providers.stay"))
    box.button(Button.Discard).setText(tr("settings", "providers.discard"))
    box.button(Button.Save).setText(tr("common", "save"))
    try:
        return Button(box.exec())
    finally:
        box.deleteLater()


def confirm(parent: QWidget, title: str, message: str, action: str) -> bool:
    """只有用户明确点击指定操作才返回 True。"""
    box = _prompt(parent, title, message, Button.Yes)
    box.button(Button.Yes).setText(action)
    try:
        return box.exec() == Button.Yes
    finally:
        box.deleteLater()
