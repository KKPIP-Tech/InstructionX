"""识别焦点控件对按键的优先权。仅查看当前控件到本窗口之间的公开 Qt 声明。"""

from collections.abc import Iterator
from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QKeySequenceEdit, QLineEdit, QPlainTextEdit, QTextEdit, QWidget


_CONTEXT = Qt.ShortcutContext
_KEY = QKeySequence.StandardKey
_TEXT = (QLineEdit, QPlainTextEdit, QTextEdit)
_LOCAL_EDITING = (
    _KEY.DeleteEndOfLine, _KEY.DeleteCompleteLine, _KEY.DeleteEndOfWord, _KEY.DeleteStartOfWord,
    _KEY.MoveToNextWord, _KEY.MoveToPreviousWord, _KEY.MoveToStartOfLine, _KEY.MoveToEndOfLine,
    _KEY.MoveToStartOfDocument, _KEY.MoveToEndOfDocument,
    _KEY.SelectNextWord, _KEY.SelectPreviousWord, _KEY.SelectStartOfLine, _KEY.SelectEndOfLine,
    _KEY.SelectStartOfDocument, _KEY.SelectEndOfDocument, _KEY.InsertParagraphSeparator,
    _KEY.InsertLineSeparator, _KEY.Bold, _KEY.Italic, _KEY.Underline,
)


@lru_cache(maxsize=1)
def _editing() -> frozenset[int]:
    """只计算本平台 Qt 文本操作。Linux 上 Ctrl+K 可能是删除到行尾。"""
    return frozenset(seq[0].toCombined() for key in _LOCAL_EDITING
                     for seq in QKeySequence.keyBindings(key) if not seq.isEmpty())


def _private(widget: QWidget, focused: bool) -> bool:
    if isinstance(widget, QLineEdit) and widget.echoMode() != QLineEdit.EchoMode.Normal:
        return True
    if widget.inputMethodHints() & (Qt.ImhHiddenText | Qt.ImhSensitiveData):
        return True
    if isinstance(widget, QKeySequenceEdit):
        return True
    # 为设置窗口预建 RHI surface 时，Qt 也会把主窗布局容器标记为原生。
    # 仅保护实际获得焦点的原生对象及明确隔离的原生子树，避免整个工作区误停。
    isolated = widget.testAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
    if (focused or isolated) and widget.testAttribute(Qt.WidgetAttribute.WA_NativeWindow):
        return True
    return widget.inherits("QWindowContainer") or widget.inherits("QWebEngineView")


def _direct(widget: QWidget, focused: bool) -> Iterator[QKeySequence]:
    """保留当前控件显式声明的局部动作，不读取第三方私有属性或改写其快捷键。"""
    for shortcut in widget.findChildren(QShortcut, options=Qt.FindChildOption.FindDirectChildrenOnly):
        if shortcut.isEnabled() and (focused or shortcut.context() != _CONTEXT.WidgetShortcut):
            yield from shortcut.keys()
    for action in widget.actions():
        if action.isEnabled() and (focused or action.shortcutContext() != _CONTEXT.WidgetShortcut):
            yield from action.shortcuts()


def protected(focus: QWidget | None, window: QWidget) -> frozenset[int] | None:
    """返回此焦点的局部入口；密码、录制器和原生子窗口让出全部按键。"""
    if focus is None or focus.window() is not window:
        return frozenset()
    reserved: set[int] = set()
    widget = focus
    while widget is not None and widget is not window:
        if _private(widget, widget is focus):
            return None
        if isinstance(widget, _TEXT):
            reserved.update(_editing())
        reserved.update(seq[0].toCombined() for seq in _direct(widget, widget is focus) if not seq.isEmpty())
        widget = widget.parentWidget()
    return frozenset(reserved)
