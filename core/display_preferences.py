"""应用私有的启动布局与默认插件偏好，与运行中窗口的状态分开存储。"""

from collections.abc import Callable
from dataclasses import dataclass

from core.interfaces.i_data_provider import DataNamespace, IDataProvider
from utils.logging_tools import LoggerManager, get_name

APP_CONFIG_PLUGIN_ID = "__app_config__"
_APP_CONFIG_TYPE = "AppConfig"
STARTUP_FULLSCREEN = "startup_fullscreen"
STARTUP_SKILLS_VISIBLE = "startup_skills_panel_visible"
STARTUP_PLUGIN_ID = "startup_plugin_id"


def ensure_app_config(provider: IDataProvider) -> None:
    """按需注册应用私有身份。并发注册时再次确认存在，实际存储错误仍向调用方报告。"""
    if provider.get_plugin_info(APP_CONFIG_PLUGIN_ID) is not None:
        return
    try:
        provider.register_plugin(APP_CONFIG_PLUGIN_ID, _APP_CONFIG_TYPE)
    except Exception:
        if provider.get_plugin_info(APP_CONFIG_PLUGIN_ID) is None:
            raise
        LoggerManager().debug(get_name(), "应用配置已由其他入口注册")


@dataclass(frozen=True)
class StartupLayout:
    """一次读取的启动偏好，默认普通窗口、显示技能面板且不自动打开插件。"""

    fullscreen: bool = False
    skills_visible: bool = True
    plugin_id: str = ""


class StartupPreferences:
    """通过宿主注入的数据服务读写启动选项，每次只写用户修改的单个键。"""

    def __init__(self, provider: Callable[[], IDataProvider]):
        self._provider = provider

    def load(self) -> StartupLayout:
        """返回启动偏好，任一键缺失、格式非法或存储不可用均独立回退。"""
        default = StartupLayout()
        return StartupLayout(
            fullscreen=self._read(STARTUP_FULLSCREEN, default.fullscreen),
            skills_visible=self._read(STARTUP_SKILLS_VISIBLE, default.skills_visible),
            plugin_id=self._read(STARTUP_PLUGIN_ID, default.plugin_id),
        )

    def _read[T: (bool, str)](self, key: str, default: T) -> T:
        """严格匹配默认值类型，损坏的插件标识不得经格式转换命中其他插件。"""
        try:
            value = self._provider().get_plugin_data(
                APP_CONFIG_PLUGIN_ID, key, DataNamespace.PRIVATE, default,
            )
        except Exception as exc:
            LoggerManager().warning(get_name(), f"读取启动设置 {key} 失败，使用默认值: {exc}")
            return default
        if type(value) is type(default) and (not isinstance(value, str) or value == value.strip()):
            return value
        LoggerManager().warning(get_name(), f"启动设置 {key} 格式无效，使用默认值")
        return default

    def save(self, key: str, enabled: bool) -> bool:
        """保存指定启动开关，失败返回 False。非启动键或非布尔值抛出 ValueError。"""
        if key not in (STARTUP_FULLSCREEN, STARTUP_SKILLS_VISIBLE) or not isinstance(enabled, bool):
            raise ValueError("启动选项需要有效的键和布尔值")
        return self._write(key, enabled)

    def save_plugin_id(self, plugin_id: str) -> bool:
        """保存插件 ID，空字符串关闭自动打开。格式非法抛出 ValueError，写失败返回 False。"""
        if not isinstance(plugin_id, str) or plugin_id != plugin_id.strip():
            raise ValueError("启动插件 ID 必须为不含首尾空白的字符串")
        return self._write(STARTUP_PLUGIN_ID, plugin_id)

    def _write(self, key: str, value: bool | str) -> bool:
        """只写已校验的单个启动偏好，避免影响当前会话和其他设置。"""
        try:
            self._provider().set_plugin_data(
                APP_CONFIG_PLUGIN_ID, key, value, DataNamespace.PRIVATE, notify=False,
            )
        except Exception as exc:
            LoggerManager().error(get_name(), f"保存启动设置 {key} 失败: {exc}")
            return False
        return True
