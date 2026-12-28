"""Qt 组合值与可移植配置文本的双向转换。逗号本身可以是一枚按键。"""

from PySide6.QtCore import QKeyCombination, Qt
from PySide6.QtGui import QKeySequence

from core.commands.bindings import MAX_STEPS, Sequence


PORTABLE = QKeySequence.SequenceFormat.PortableText
NATIVE = QKeySequence.SequenceFormat.NativeText
DEAD_KEYS = frozenset(key for key in Qt.Key if key.name.startswith("Key_Dead_"))
MODIFIERS = frozenset((
    Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
    Qt.Key.Key_AltGr, Qt.Key.Key_Super_L, Qt.Key.Key_Super_R, Qt.Key.Key_Hyper_L,
    Qt.Key.Key_Hyper_R, Qt.Key.Key_Direction_L, Qt.Key.Key_Direction_R,
))


def normalize(keys: QKeySequence) -> Sequence:
    """将 Qt 序列转换为一至两个组合值，空键、未知键和纯修饰键抛出 ValueError。"""
    if not 1 <= keys.count() <= MAX_STEPS:
        raise ValueError("需要一段或两段按键")
    steps = tuple(keys[index] for index in range(keys.count()))
    if any(not step.key() or step.key() in MODIFIERS or step.key() in DEAD_KEYS
           or step.key() == Qt.Key.Key_unknown for step in steps):
        raise ValueError("无效的主键")
    return tuple(step.toCombined() for step in steps)


def parse(text: str) -> Sequence:
    """解析一个完整 PortableText 字符串，遇到非法或截断的序列抛出 ValueError。"""
    if not isinstance(text, str) or not text.strip() or "\x00" in text:
        raise ValueError("需要有效的按键文本")
    keys = QKeySequence.fromString(text.strip(), PORTABLE)
    sequence = normalize(keys)
    if normalize(QKeySequence.fromString(keys.toString(PORTABLE), PORTABLE)) != sequence:
        raise ValueError("按键无法往返转换")
    return sequence


def to_qt(sequence: Sequence) -> QKeySequence:
    """从已规范化的组合值元组构建一条 Qt 序列。"""
    return QKeySequence(*(QKeyCombination.fromCombined(step) for step in sequence))


def portable(sequence: Sequence) -> str:
    """返回一条完整序列的存储形式。"""
    return to_qt(sequence).toString(PORTABLE)


def native(sequence: Sequence) -> str:
    """返回当前平台展示的序列文本，例如 macOS 的 Command 符号。"""
    return to_qt(sequence).toString(NATIVE)
