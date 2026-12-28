"""快捷键私有设置。保留未识别的数据，只替换明确编辑的覆盖。"""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from enum import StrEnum

from core.commands.bindings import Bindings, Sequence
from core.commands.builtins import FIXED
from core.display_preferences import APP_CONFIG_PLUGIN_ID, ensure_app_config
from core.interfaces.i_data_provider import DataNamespace, IDataProvider
from utils.logging_tools import LoggerManager, get_name


STORAGE_KEY = "shortcut_bindings"
VERSION = 1
DEFAULT_WAIT_MS = 1500
EXTENDED_WAIT_MS = 3000
WAIT_OPTIONS = (DEFAULT_WAIT_MS, EXTENDED_WAIT_MS)
OVERRIDES = "overrides"
WAIT_KEY = "timeout_ms"
_VERSION_KEY = "version"


class Issue(StrEnum):
    """供设置页翻译的失败类型，不将原始配置、路径或异常展示给用户。"""

    READ = "read"
    VERSION = "version"
    DAMAGED = "damaged"
    CHANGED = "changed"
    WRITE = "write"
    INSTALL = "install"
    COMPENSATION = "compensation"


class SettingsError(Exception):
    """应用失败时携带恢复状态，由界面保留未提交草稿。"""

    def __init__(self, issue: Issue) -> None:
        self.issue = issue
        super().__init__(issue.value)


def defaults() -> dict:
    """返回新建应用的最小配置，每次创建独立容器。"""
    return {_VERSION_KEY: VERSION, OVERRIDES: {}}


@dataclass(frozen=True, slots=True)
class Document:
    """当前磁盘值与解析结果分离。单条损坏时只隔离该条，未知版本整份只读。"""

    raw: dict = field(default_factory=defaults)
    values: dict[str, Bindings] = field(default_factory=dict)
    invalid: frozenset[str] = frozenset()
    issue: Issue | None = None
    wait_ms: int = DEFAULT_WAIT_MS
    invalid_wait: bool = False


def _keys(values: object, parse: Callable[[str], Sequence]) -> Bindings:
    if not isinstance(values, list):
        raise ValueError("快捷键覆盖必须为列表")
    return tuple(dict.fromkeys(parse(value) for value in values))


def decode(data: object, parse: Callable[[str], Sequence]) -> Document:
    """校验 v1 配置，保留所有可恢复的原始声明，不从配置导入或查找可执行代码。"""
    if not isinstance(data, dict) or type(data.get(_VERSION_KEY)) is not int:
        return Document(issue=Issue.DAMAGED)
    if data[_VERSION_KEY] != VERSION:
        return Document(issue=Issue.VERSION)
    raw = data.get(OVERRIDES)
    if not isinstance(raw, dict) or not all(isinstance(key, str) and key.strip() for key in raw):
        return Document(issue=Issue.DAMAGED)
    overrides, invalid = {}, set()
    for name, values in raw.items():
        if name in FIXED:
            invalid.add(name)
            continue
        try:
            overrides[name] = _keys(values, parse)
        except (ValueError, TypeError, OverflowError):
            invalid.add(name)
    wait = data.get(WAIT_KEY, DEFAULT_WAIT_MS)
    valid = type(wait) is int and wait in WAIT_OPTIONS
    return Document(deepcopy(data), overrides, frozenset(invalid),
                    wait_ms=wait if valid else DEFAULT_WAIT_MS, invalid_wait=not valid)


class ShortcutStore:
    """执行版本检查和单点写入，Qt 发布失败时尽力补偿。所有写入都关闭数据广播。"""

    def __init__(self, provider: Callable[[], IDataProvider], parse: Callable[[str], Sequence]) -> None:
        self._provider = provider
        self._parse = parse
        self._pending_recovery: dict | None = None

    def load(self) -> Document:
        """返回可编辑配置或带错误原因的只读回退，不自行改写损坏数据。"""
        try:
            provider = self._provider()
            ensure_app_config(provider)
            document = decode(self._read(provider), self._parse)
        except Exception as error:
            LoggerManager().warning(get_name(), f"读取快捷键失败，类型 {type(error).__name__}")
            return Document(issue=Issue.READ)
        if document.issue or document.invalid or document.invalid_wait:
            LoggerManager().warning(get_name(), f"快捷键配置回退，原因 {document.issue}，隔离 {len(document.invalid)} 项")
        return document

    @staticmethod
    def _read(provider: IDataProvider) -> object:
        return provider.get_plugin_data(APP_CONFIG_PLUGIN_ID, STORAGE_KEY, DataNamespace.PRIVATE, defaults())

    @staticmethod
    def _write(provider: IDataProvider, data: dict) -> None:
        provider.set_plugin_data(APP_CONFIG_PLUGIN_ID, STORAGE_KEY, deepcopy(data),
                                 DataNamespace.PRIVATE, notify=False)

    def commit(self, previous: Document, data: dict, install: Callable[[Document], None]) -> Document:
        """写入一次完整配置再安装。并发变化、落盘或补偿失败时抛出 SettingsError。"""
        if previous.issue is not None:
            raise SettingsError(previous.issue)
        document = decode(data, self._parse)
        if document.issue is not None or document.invalid - previous.invalid:
            raise SettingsError(Issue.DAMAGED)
        try:
            provider = self._provider()
            current = self._read(provider)
            if current != previous.raw and (self._pending_recovery is None or current != self._pending_recovery):
                raise SettingsError(Issue.CHANGED)
            self._write(provider, document.raw)
            self._pending_recovery = None
        except SettingsError:
            raise
        except Exception as error:
            self._raise(Issue.WRITE, error)
        try:
            install(document)
        except Exception as error:
            self._compensate(provider, previous, document)
            self._raise(Issue.INSTALL, error)
        return document

    def _compensate(self, provider: IDataProvider, old: Document, new: Document) -> None:
        """撤回刚刚写入的完整快照。其他写者已更新时绝不覆盖其数据。"""
        try:
            if self._read(provider) != new.raw:
                raise SettingsError(Issue.CHANGED)
            self._pending_recovery = new.raw
            self._write(provider, old.raw)
            self._pending_recovery = None
        except Exception as error:
            self._raise(Issue.COMPENSATION, error)

    @staticmethod
    def _raise(issue: Issue, error: Exception) -> None:
        LoggerManager().error(get_name(), f"快捷键应用失败，阶段 {issue}，类型 {type(error).__name__}")
        raise SettingsError(issue) from error
