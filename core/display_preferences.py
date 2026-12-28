"""应用私有的启动布局偏好，与运行中窗口的状态分开存储。"""

from collections.abc import Callable
from dataclasses import dataclass

from core.interfaces.i_data_provider import DataNamespace, IDataProvider
from utils.logging_tools import LoggerManager, get_name

APP_CONFIG_PLUGIN_ID = "__app_config__"
STARTUP_FULLSCREEN = "startup_fullscreen"
STARTUP_SKILLS_VISIBLE = "startup_skills_panel_visible"


@dataclass(frozen=True)
class StartupLayout:
    """一次读取的启动布局，缺省值保持旧版普通窗口和可见技能面板。"""

    fullscreen: bool = False
    skills_visible: bool = True


class StartupPreferences:
    """通过宿主注入的数据服务读写启动选项，每次只写用户修改的单个键。"""

    def __init__(self, provider: Callable[[], IDataProvider]):
        self._provider = provider

    def load(self) -> StartupLayout:
        """读取两个布尔值，任一键缺失、格式非法或存储不可用均独立回退。"""
        default = StartupLayout()
        return StartupLayout(
            fullscreen=self._read(STARTUP_FULLSCREEN, default.fullscreen),
            skills_visible=self._read(STARTUP_SKILLS_VISIBLE, default.skills_visible),
        )

    def _read(self, key: str, default: bool) -> bool:
        """不将旧数据中的字符串或数字当成开关，避免意外进入全屏。"""
        try:
            value = self._provider().get_plugin_data(
                APP_CONFIG_PLUGIN_ID, key, DataNamespace.PRIVATE, default,
            )
        except Exception as exc:
            LoggerManager().warning(get_name(), f"读取启动设置 {key} 失败，使用默认值: {exc}")
            return default
        if isinstance(value, bool):
            return value
        LoggerManager().warning(get_name(), f"启动设置 {key} 格式无效，使用默认值")
        return default

    def save(self, key: str, enabled: bool) -> bool:
        """保存指定启动开关，失败返回 False。非启动键或非布尔值抛出 ValueError。"""
        if key not in (STARTUP_FULLSCREEN, STARTUP_SKILLS_VISIBLE) or not isinstance(enabled, bool):
            raise ValueError("启动选项需要有效的键和布尔值")
        try:
            self._provider().set_plugin_data(
                APP_CONFIG_PLUGIN_ID, key, enabled, DataNamespace.PRIVATE, notify=False,
            )
        except Exception as exc:
            LoggerManager().error(get_name(), f"保存启动设置 {key} 失败: {exc}")
            return False
        return True
