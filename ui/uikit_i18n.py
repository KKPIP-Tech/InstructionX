"""把框架 XML 语言选择同步到 UIKit 默认文案，保持各插件窗口的作用域独立。"""

from PySide6.QtCore import QLocale, QObject, Slot
from PySide6.QtWidgets import QWidget

from core.i18n import LanguageManager, get_language_manager
from InstructionX_UIKit import set_language
from utils.logging_tools import LoggerManager, get_name


def _locale(code: str) -> QLocale:
    """保留地区信息，自定义 XML 语言无法映射到 Qt 时按 UIKit 约定回退英文。"""
    locale = QLocale(code)
    if locale.language() == QLocale.Language.C:
        LoggerManager().warning(get_name(), f"Qt 无法识别语言 {code!r}，UIKit 默认文案使用英文")
        return QLocale(QLocale.Language.English)
    return locale


class _AppLanguage(QObject):
    """与语言管理器同生命周期，在 GUI 线程刷新已经打开和此后创建的控件。"""

    def __init__(self, manager: LanguageManager) -> None:
        super().__init__(manager)
        manager.language_changed.connect(self.sync)

    @Slot()
    def sync(self) -> None:
        """取当前值，避免较早排队的语言通知回写过期状态。"""
        set_language(_locale(self.parent().current_language()))


def install_uikit_language() -> None:
    """在 GUI 入口安装一次语言桥，重复初始化时只同步当前语言。"""
    manager = get_language_manager()
    binding = manager.findChild(_AppLanguage)
    if binding is None:
        binding = _AppLanguage(manager)
    binding.sync()


class _PluginLanguage(QObject):
    """随插件根销毁的监听器，只管理由框架设置的语言，不写入插件翻译表。"""

    def __init__(self, root: QWidget, plugin_id: str) -> None:
        super().__init__(root)
        self.plugin_id = plugin_id
        self._assigned: QLocale | None = None
        self._manager = get_language_manager()
        self._manager.language_changed.connect(self.sync)
        self._manager.plugin_language_changed.connect(self._on_plugin_language)

    @Slot(str, str)
    def _on_plugin_language(self, plugin_id: str, _code: str) -> None:
        """忽略其他插件的覆盖变更。"""
        if self.plugin_id == plugin_id:
            self.sync()

    @Slot()
    def sync(self) -> None:
        """仅在插件有效语言与框架不同或显式覆盖时建立局部作用域。"""
        root = self.parent()
        # 1.0.5 尚无公开的直接作用域读取接口，不能用继承后的 locale 猜测所有者。
        binding = getattr(root, "_uik_i18n", None)
        if getattr(binding, "language", None) != self._assigned:
            return
        current = self._manager.current_language()
        effective = self._manager.effective_plugin_language(self.plugin_id)
        override = self._manager.plugin_language_override(self.plugin_id)
        target = _locale(effective) if override or effective != current else None
        if target != self._assigned:
            self._assigned = target
            set_language(target, root=root)


def bind_plugin_language(root: QWidget, plugin_id: str | None) -> None:
    """绑定实际挂载的插件根，未声明 ID 的旧插件直接继承应用语言。"""
    if not isinstance(plugin_id, str) or not plugin_id:
        return
    binding = getattr(root, "_instructionx_language", None)
    if binding is None:
        binding = _PluginLanguage(root, plugin_id)
        root._instructionx_language = binding
    else:
        # 旧插件可能将同一缓存根交给新实例，后续只响应当前归属的覆盖。
        binding.plugin_id = plugin_id
    binding.sync()
