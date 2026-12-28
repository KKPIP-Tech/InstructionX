"""设置窗口及其子窗口的初始尺寸，统一按所在屏幕的逻辑像素计算。"""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QDialog

# availableGeometry 已避开任务栏，额外空间留给原生标题栏、窗口边框和外侧留白。
_SCREEN_INSET = QSize(48, 88)


def available_dialog_size(dialog: QDialog) -> QSize:
    """返回父窗口所在屏幕可容纳的客户区尺寸，独立窗口用自身屏幕。"""
    owner = dialog.parentWidget() or dialog
    return owner.screen().availableGeometry().size() - _SCREEN_INSET


def fit_dialog(dialog: QDialog, preferred: QSize, minimum: QSize | None = None) -> None:
    """按可用客户区收缩首选大小和可选下限，大屏沿用原布局。"""
    available = available_dialog_size(dialog)
    if minimum is not None:
        dialog.setMinimumSize(minimum.boundedTo(available))
    dialog.resize(preferred.boundedTo(available))
