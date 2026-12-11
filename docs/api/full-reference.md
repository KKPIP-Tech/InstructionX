# API 完整参考

> 所有核心类的完整 API 索引

---

## 1. 核心模块导入

### 1.1 从 core 导入（核心实现类）

```python
# 插件系统
from core import PluginManager, IPlugin, IPluginInfo

# 数据层
from core import DataProvider, DataNamespace

# 后台任务
from core import BackgroundTaskManager, TaskType, TaskStatus, BackgroundTask, ScheduledTask, LongRunningTask
```

### 1.2 从 core.interfaces 导入（抽象接口，推荐）

```python
# 抽象接口层（推荐用于插件开发）
from core.interfaces import IPlugin, IPluginInfo, IDataProvider, ITaskManager
from core.interfaces import TaskType, TaskStatus
from core.interfaces import ILLMService, Message, ChatResponse, EmbeddingResponse, ModelInfo
from core.llm import UsageInfo  # UsageInfo 不在 core.interfaces.__all__ 中，需从 core.llm 导入
from core.interfaces import ILogger, PluginServices
```

### 1.3 从 core.data.data_provider 导入

```python
# 数据层
from core.data.data_provider import DataProvider, DataNamespace, DataProviderError
```
> 注意：`DataProviderError` 未从 `core` 主模块导出，需使用上述路径导入。

### 1.4 从 core.llm 导入

```python
# LLM 核心层
from core.llm import get_llm_provider

# LLM 插件服务层（推荐插件开发者使用）
from core.llm import get_llm_plugin_service

# LLM 数据类型（也可从 core.interfaces 导入，推荐方式）
from core.llm import Message, ChatResponse, EmbeddingResponse, ModelInfo, UsageInfo
from core.llm import (
    UsageSource, RequestStatus, AttemptStatus, LLMOperation,
    LLMUsage, RequestConfigSnapshot, LLMRequestRecord, LLMRequestAttempt,
    LLMSessionRecord, LLMTurnRecord, RequestRecordStore,
    RequestRuntime, RuntimeRequest, LLMAnalytics,
)

# LLM 服务层数据类型
from core.llm import (
    Conversation, ToolResult, UsageStats, StreamChunk,
    ImageResult, AudioResult, ProviderInfo, ToolChatResult, ToolDefinition
)

# LLM 默认引用常量（消除 "default" 魔法字符串）
from core.llm.types import DEFAULT_PROVIDER, DEFAULT_MODEL

# LLM 配置
from core.llm import LLMConfig, ProviderConfig

# LLM Provider 接口
from core.llm import ILLM

# LLM 用量持久化
from core.llm import UsageRecordStore, get_usage_record_store

# LLM 缓存相关
from core.llm import CacheInfo, CacheType, CacheAdapter, get_cache_adapter, DEFAULT_CACHE_CONFIG

# LLM 插件服务层类
from core.llm import LLMPluginService, get_llm_plugin_service
from core.llm import ConversationManager, ToolCallExecutor, ToolRegistry

# LLM 异常
from core.llm.exceptions import (
    LLMException, ConfigurationError, AuthenticationError, APIError,
    RateLimitError, InvalidRequestError, ModelNotSupportedError,
    ConnectionError, TimeoutError, StreamingError
)
```

### 1.5 从 core.mcp 导入

```python
# MCP 核心
from core.mcp import get_mcp_manager, MCPManager

# MCP 配置
from core.mcp import MCPConfig, MCPServerConfig, MCPRemoteServerConfig

# MCP Server / Client / Bridge
from core.mcp import MCPHostServer, MCPClientManager, MCPBridge, MCPServerConnection

# MCP 插件接口
from core.mcp import IMCPTool, IMCPClient
```

### 1.6 从 core.i18n 导入

```python
# 语言管理器（LanguageManager/get_language_manager/tr 为 PEP-562 惰性导出）
from core.i18n import get_language_manager, LanguageManager, tr

# 数据模型与回退组件（纯 Python，直接导出）
from core.i18n import (
    TextCatalog, load_catalog, CatalogCache,
    ERROR_TEXT, resolve_language_code, lookup_template, format_template,
    DEFAULT_LANGUAGE, I18nSettingsStore, PluginTextRegistry,
    resolve_i18n_field,
)

# 插件多语言取词接口（抽象接口，推荐用于插件开发）
from core.interfaces import ILocalizationFacade
```

---

## 2. 插件系统 API

### 2.1 PluginManager

**文件**: `core/plugin/manager.py`

| 方法 | 说明 | 返回值 |
|------|------|--------|
| `get_plugin_manager()` | 获取单例实例 | PluginManager |
| `PluginManager()` | 获取单例实例 | PluginManager |
| `load_plugins()` | 加载所有插件 | None |
| `load_official_plugins()` | 加载官方插件 | List[IPlugin] |
| `load_thirdparty_plugins()` | 加载第三方插件 | List[IPlugin] |
| `get_plugin_load_failures()` | 获取最近一次加载的依赖/入口失败列表 | List[PluginLoadFailure] |
| `get_service_health(plugin_id)` | 获取插件最严重核心服务的健康快照 | HealthSnapshot |
| `get_unavailable_capabilities(plugin_id)` | 获取完全不可用的核心能力名称列表 | List[str] |
| `get_service_health_issues()` | 获取全部降级或不可用插件的健康快照 | Dict[str, HealthSnapshot] |
| `cancel_all_plugin_tasks()` | 取消全部插件拥有的任务并汇总未结束数量 | Dict[str, int] |
| `release_plugin_resources(plugin_id)` | 回收插件任务、订阅、API 和生命周期资源 | ResourceReleaseReport |
| `shutdown_plugins()` | 卸载全部插件并返回逐插件回收报告 | List[ResourceReleaseReport] |
| `get_all_plugins()` | 获取所有插件 | List[IPlugin] |
| `get_plugin_by_id(plugin_id)` | 根据 UUID 获取插件 | Optional[IPlugin] |
| `get_plugin_by_name(name)` | 根据名称获取插件 | Optional[IPlugin] |
| `get_plugin_id_by_name(name)` | 根据名称获取 UUID | Optional[str] |
| `get_plugin_id_by_type_id(plugin_type_id)` | 根据类型 ID 获取 UUID | Optional[str] |
| `get_plugin_by_type_id(plugin_type_id)` | 根据类型 ID 获取插件 | Optional[IPlugin] |
| `get_official_plugins()` | 获取官方插件列表 | List[IPlugin] |
| `get_thirdparty_plugins()` | 获取第三方插件列表 | List[IPlugin] |
| `reload_plugins()` | 重新加载所有插件 | None |
| `register_plugin(plugin, is_official)` | 手动注册插件 | None |
| `unregister_plugin(plugin_name)` | 移除插件 | None |
| `uninstall_plugin(plugin_id, remove_data=False)` | 完整卸载插件（六步流程：运行时卸载 → 注册表移除 → 删除目录 → 清理 UUID → 清理排序/分组/版本注册表/语言覆盖 → 可选删数据） | Dict（`{success, message, warnings}`） |
| `move_plugin_to_scope(plugin_id, target_scope)` | 把已安装插件在官方 / 第三方目录之间移动（UUID 与数据随目录保留，分组排序记录清除；成功后由调用方 `reload_plugins()`） | Dict（`{success, message, warnings}`） |
| `get_groups(scope)` | 获取指定 scope 的用户自定义分组列表（`"official"` / `"thirdparty"`） | List[PluginGroup] |
| `save_groups(scope, groups, order=None)` | 保存分组配置与面板统一顺序（分组与未分组插件混排） | bool |
| `get_sorted_plugins(scope)` | 按面板统一顺序返回渲染序列（分组与未分组插件混排） | List[tuple] |
| `apply_custom_order()` | 应用自定义顺序 | None |
| `save_plugin_order(official_plugin_ids, thirdparty_plugin_ids)` | 保存插件顺序 | bool |
| `get_official_plugin_ids()` | 获取官方插件 UUID 列表 | List[str] |
| `get_thirdparty_plugin_ids()` | 获取第三方插件 UUID 列表 | List[str] |
| `get_plugin_api(plugin_id)` | 获取插件 API 信息 | Optional[Dict] |
| `get_all_apis()` | 获取所有 API | Dict |
| `unregister_plugin_api(plugin_id)` | 移除插件 API 注册 | None |
| `register_plugin_api(plugin_id, service_instance, api_descriptions)` | 注册插件 API | None |
| `get_api_description(plugin_id, method_name=None)` | 获取 API 结构化描述 | Dict |
| `call_plugin_method(caller_id, plugin_id, method_name, **kwargs)` | 跨插件调用 | Any |
| `get_all_function_tools()` | 获取 MCP 工具列表 | List[Dict]（工具名 `sanitize_tool_name(f"{plugin_id}__{method_name}")`） |

启动加载会先由 `core/plugin/plugin_startup.py` 读取 `IXPlugin.json.dependencies`
并安装缺失依赖，再由 `core/plugin/plugin_module_loader.py` 导入插件入口。
依赖安装失败、入口无效、导入异常和缺少模块都会形成结构化失败项；主窗口首次
显示后统一弹出提示框。`docs/`、`assets/` 等不含插件特征文件的资源目录会被
静默跳过，不会被误报为插件。

核心服务健康类型定义在 `core/interfaces/health.py`：`HealthStatus` 包含
`UNKNOWN / HEALTHY / DEGRADED / UNAVAILABLE`，`HealthErrorCode` 包含配置、资源、
网络、权限、持久化、插件代码和内部错误。`HealthSnapshot` 包含状态、错误码、
脱敏消息、UTC 时间戳和关联 ID。`core/plugin/service_health.py` 按插件与能力
聚合状态，任一必需服务不可用不会被后续健康服务覆盖。

`core/application_lifecycle.py` 提供 `ApplicationLifecycle.shutdown(timeout=15.0)`，
按外部调用、任务、MCP、插件、任务管理器、LLM、用量、DataProvider、UI 的顺序
关闭资源并返回 `ShutdownReport`。报告含逐步骤状态、耗时、异常和全局超时；
重复调用返回 skipped，单步失败不阻断后续清理。

#### GitHubPluginInstaller 主要 API

**文件**: `core/plugin/github_plugin_installer.py`

| 方法 | 说明 | 返回 |
|------|------|------|
| `inspect_repository(github_url, key_id="")` | 检查 GitHub 仓库，返回插件列表、仓库可见性和所用 Key | RepoInspectionResult |
| `install_from_url(github_url, ..., key_id="")` | 从 GitHub URL 安装插件，私有仓库使用指定或绑定 Key | List[InstallResult] |
| `inspect_local_package(zip_path, target_scope=None)` | 识别本地插件包：单插件 / 插件集 / 无效，并预演各插件的安装关系（新装/升级/降级/重装）、目标范围（随 `target_scope`）与默认勾选；只读，不落盘 | LocalPackageInspection |
| `install_from_zip(zip_path, target_dir=None, progress_callback=None, selected_plugins=None, target_scope=None)` | 从本地 zip 安装/升级/降级插件（自动识别单插件与插件集；`selected_plugins` 按包内相对路径或插件 id 筛选；`target_scope` 决定新插件的目标目录，已安装同 id 插件沿用原目录） | List[InstallResult] |
| `get_available_versions(source_url, descriptor_path="", key_id="")` | 使用绑定 Key 列出远程仓库可用版本（按插件版本号降序） | List[ReleaseInfo] |
| `install_release(owner, repo, tag, target_dir, selected_plugins=None, progress_callback=None, key_id="")` | 使用绑定 Key 安装指定 GitHub Release tag | List[InstallResult] |

`PluginCandidate`、`PluginInfo` 和 `ReleaseInfo` 末尾均带可选 `framework_compatibility` 结果字段，由 `core/plugin/framework_compatibility.py` 根据 `compatible_framework_versions` 生成。结果包含 `status`、`current_version`、`declared_versions`、`invalid_entries` 和 `is_verified`。只有合法非空数组精确包含当前 `APP_VERSION` 时 `is_verified=True`；缺字段、未列入或非法声明均为未验证，由安装界面允许用户取消或主动继续。上述安装方法的公开签名不变。

`core/github/` 同时提供 `GitHubKeyManager`、`PluginSourceKeyBinder` 和 `GitHubApiClient`；这些是框架内部服务，不加入面向插件的 `PluginServices`。

### 2.2 IPlugin

**文件**: `core/interfaces/i_plugin.py`（抽象接口定义）<br>推荐使用 `core/plugin/plugin_interface.py`（框架实现，含控件缓存）

| 属性/方法 | 类型 | 说明 |
|-----------|------|------|
| `plugin_name` | property (abstract) | 插件名称 |
| `plugin_id` | property | 插件 UUID |
| `skill_icon` | property | 技能按钮图标 |
| `skill_description` | property | 技能描述 |
| `skill_tooltip` | property | 工具提示 |
| `plugin_info` | property | 插件信息对象 |
| `llm_tools` | property | LLM 工具列表（用于 MCP/Function Calling） |
| `_create_widget(parent, data_provider)` | method (abstract) | 创建 UI |
| `get_widget(parent=None, data_provider=None)` | method | 获取 Widget（接口基类无缓存，直接调用 `_create_widget`；缓存机制由 `core/plugin/plugin_interface.py` 中的实现提供，返回缓存前经 `shiboken6.isValid()` 校验，C++ 对象已销毁则丢弃失效缓存并重建） |
| `on_plugin_loaded(plugin_id=None, **kwargs)` | method | 加载完成回调（PluginManager 调用时不传参数，向后兼容旧插件） |
| `on_plugin_unloaded()` | method | 卸载/热重载前回调（框架在销毁插件实例前调用；子类可重写以释放资源，默认空实现保证向后兼容） |

### 2.3 IPluginInfo

**文件**: `core/interfaces/i_plugin_info.py`（推荐导入路径）

| 属性 | 类型 | 说明 |
|------|------|------|
| `version` | property | 插件版本 |
| `developer` | property | 开发者名称 |
| `developer_email` | property | 开发者邮箱 |
| `developer_website` | property | 开发者网站 |
| `is_free` | property | 是否免费 |
| `description` | property | 详细描述 |
| `service_api` | property | API 定义字典 |
| `skill_icon` | property | 技能图标 |
| `skill_description` | property | 技能描述 |
| `plugin_type_id` | property | 插件类型标识符（必选，用于代码层面识别） |
| `tags` | property | 标签列表（可选） |
| `dependencies` | property | 插件依赖项（可选） |
| `default_language` | property | 插件默认语言（可选，ISO 639-1 代码，对应 `text/<代码>.xml`；默认 `None` = 跟随框架默认语言） |

---

## 3. 数据层 API

### 3.1 DataProvider

**文件**: `core/data/data_provider.py`

| 方法 | 说明 | 返回值 |
|------|------|--------|
| `DataProvider(data_dir=None, data_filename="data.json")` | 获取单例实例（参数均有默认值） | DataProvider |
| `register_plugin(instance_id, plugin_type)` | 注册插件 | None |
| `unregister_plugin(instance_id)` | 注销插件 | None |
| `get_active_instance(plugin_type)` | 获取活跃实例 | Optional[str] |
| `set_active_instance(instance_id)` | 设置活跃实例 | None |
| `get_plugin_data(instance_id, key, namespace, default)` | 获取数据 | Any |
| `set_plugin_data(instance_id, key, value, namespace, notify)` | 设置数据，notify 默认 True，控制是否通知订阅者 | None |
| `get_all_plugin_data(instance_id, namespace)` | 获取所有数据 | Dict |
| `subscribe(subscriber_id, target_plugin_id, target_key, callback)` | 订阅数据 | None |
| `unsubscribe(subscriber_id, target_plugin_id=None)` | 取消订阅，target_plugin_id 为 None 时取消所有订阅 | None |
| `publish(publisher_id, key, value, namespace)` | 发布数据 | None |
| `publish_async(publisher_id, key, value, policy)` | 持久化后按 REJECT/COALESCE/DROP_OLDEST 策略异步分发 | PublishReceipt |
| `get_event_delivery_stats(subscriber_id)` | 获取异步队列、送达、合并、丢弃、失败和延迟指标 | EventDeliveryStats |
| `save_asset(plugin_id, filename, content)` | 保存资源 | str |
| `get_asset_path(relative_path)` | 获取绝对路径 | str |
| `load_asset(relative_path)` | 加载资源 | bytes |
| `get_plugin_assets_dir(plugin_id)` | 获取资源目录 | str |
| `load_data(force_reload)` | 加载数据 | Dict |
| `save_data()` | 保存数据 | None |
| `clear_cache()` | 清除缓存 | None |
| `close()` | 停止异步事件邮箱并关闭持久化连接；JSON 后端也可安全重复调用，SQLite 后续访问可按惰性连接语义重开 | None |
| `get_all_plugins()` | 获取所有插件 | Dict |
| `get_plugin_info(instance_id)` | 获取插件信息 | Optional[Dict] |
| `reset_all_data()` | 重置所有数据 | None |

### 3.2 DataNamespace

**文件**: `core/data/data_provider.py`

| 枚举值 | 说明 |
|--------|------|
| `DataNamespace.PRIVATE` | 私有数据 |
| `DataNamespace.PUBLIC` | 公共数据 |

---

## 4. 后台任务 API

### 4.1 BackgroundTaskManager

**文件**: `core/task/background_task.py`

> 注意: `BackgroundTaskManager` 采用单例模式，直接调用 `BackgroundTaskManager()` 获取单例实例。

| 方法 | 说明 | 返回值 |
|------|------|--------|
| `BackgroundTaskManager()` | 获取单例实例（单例模式） | BackgroundTaskManager |
| `register_sync_task(plugin_id, name, func, callback, args, kwargs)` | 注册同步任务 | str (task_id) |
| `register_async_task(plugin_id, name, func, callback, args, kwargs)` | 注册异步任务 | Optional[str]（task_id；shutdown 后为 None） |
| `register_priority_task(plugin_id, name, func, priority, args, kwargs)` | 按 `TaskPriority` 注册独立池短任务 | Optional[str]（队列/配额满或 shutdown 后为 None） |
| `register_cancellable_task(plugin_id, name, func, callback, args, kwargs, priority)` | 注册首参数接收 `CancellationToken` 的协作任务 | Optional[str] |
| `request_task_cancellation(task_id, timeout=None)` | 请求协作取消，实际停止前为 `CANCELLING` | CancellationResult |
| `register_scheduled_task(plugin_id, name, func, interval, callback, args, kwargs, overlap_policy)` | 注册定时任务并指定重入策略 | Optional[str]（task_id；shutdown 后为 None） |
| `register_scheduled_task_factory(plugin_id, func, callback)` | 注册任务工厂 | None |
| `restore_scheduled_tasks(plugin_id)` | 恢复定时任务 | int |
| `enable_scheduled_task(task_id)` | 启用定时任务 | bool |
| `disable_scheduled_task(task_id)` | 禁用定时任务 | bool |
| `unregister_scheduled_task(task_id)` | 注销定时任务 | bool |
| `register_long_running_task(plugin_id, name, func, callback, stop_callback, status_callback, auto_restart, args, kwargs)` | 注册长期任务 | Optional[str]（task_id；shutdown 后为 None） |
| `register_long_running_task_factory(plugin_id, func, callback, stop_callback, status_callback, restore_callback)` | 注册长期任务工厂 | None |
| `restore_long_running_tasks(plugin_id)` | 恢复长期任务 | int |
| `stop_long_running_task(task_id, delete_from_storage)` | 停止长期任务 | bool |
| `update_long_running_task_status(task_id, status)` | 更新长期任务状态 | bool |
| `get_long_running_tasks(plugin_id)` | 获取长期任务列表 | List[LongRunningTask] |
| `get_task(task_id)` | 获取任务 | Optional[BackgroundTask] |
| `get_tasks_by_plugin(plugin_id)` | 获取插件任务 | List[BackgroundTask] |
| `get_all_tasks()` | 获取所有任务 | List[BackgroundTask] |
| `get_task_status(task_id)` | 获取任务状态 | Optional[TaskStatus] |
| `get_scheduled_tasks(plugin_id)` | 获取定时任务 | List[ScheduledTask] |
| `cancel_task(task_id)` | 旧状态取消 API，运行中函数仍可能继续执行；新代码使用 `request_task_cancellation` | bool |
| `clear_completed_tasks(plugin_id)` | 清理已完成任务 | int |
| `shutdown()` | 关闭任务管理器 | None |

### 4.2 TaskType

**文件**: `core/task/task_model.py`（**枚举单一来源为 `core/interfaces/i_task_manager.py`，task_model.py 仅 re-export 保持导入路径**）

| 枚举值 | 说明 |
|--------|------|
| `TaskType.SYNC` | 同步任务 |
| `TaskType.ASYNC` | 异步任务 |
| `TaskType.SCHEDULED` | 定时任务 |
| `TaskType.LONG_RUNNING` | 长期任务 |

### 4.3 TaskStatus

**文件**: `core/task/task_model.py`（**枚举单一来源为 `core/interfaces/i_task_manager.py`，task_model.py 仅 re-export 保持导入路径**）

| 枚举值 | 说明 |
|--------|------|
| `TaskStatus.PENDING` | 待执行 |
| `TaskStatus.RUNNING` | 执行中 |
| `TaskStatus.COMPLETED` | 已完成 |
| `TaskStatus.FAILED` | 执行失败 |
| `TaskStatus.CANCELLED` | 已取消 |
| `TaskStatus.STOPPED` | 已停止 |

---

## 5. LLM Provider API

### 5.1 LLMProvider

**文件**: `core/llm/llm_provider.py`

| 方法 | 说明 | 返回值 |
|------|------|--------|
| `get_llm_provider()` | 获取单例实例 | LLMProvider |
| `chat(messages, provider, model, temperature, max_tokens, **kwargs)` | 同步聊天，支持 tools 等参数通过 kwargs 传递 | ChatResponse |
| `stream_chat(messages, provider, model, temperature, max_tokens, callback, **kwargs)` | 流式聊天（callback 签名 `(chunk: str, done: bool)`） | str（完整文本；聚合响应在 last_stream_response） |
| `async_chat(messages, provider, model, temperature, max_tokens, **kwargs)` | 异步聊天 | ChatResponse |
| `async_stream_chat(messages, provider, model, temperature, max_tokens, **kwargs)` | 异步流式聊天 | AsyncIterator |
| `embed(texts, provider, model, **kwargs)` | 文本嵌入 | List[EmbeddingResponse] |
| `async_embed(texts, provider, model, **kwargs)` | 异步文本嵌入 | List[EmbeddingResponse] |
| `get_models(provider)` | 获取模型列表 | Dict[str, List[ModelInfo]] |
| `refresh_provider_models(provider_name, force)` | 刷新指定 Provider 模型 | List[ModelInfo] |
| `refresh_all_models(force)` | 刷新所有模型 | Dict[str, List[ModelInfo]] |
| `get_cached_models(provider_name)` | 获取缓存模型 | List[ModelInfo] |
| `get_provider(name)` | 获取 Provider 实例 | Optional[ILLM] |
| `get_all_providers()` | 获取所有 Provider | Dict[str, ILLM] |
| `get_enabled_providers(feature)` | 获取启用的 Provider | Dict[str, ILLM] |
| `add_provider(name, config)` | 添加 Provider | None |
| `remove_provider(name)` | 移除 Provider | bool |
| `reload_config()` | 重新加载配置（公开入口已具备版本比对惰性刷新，本方法为强制热重载） | None |
| `get_provider_health(name=None)` | 健康状态（None 返回全量 dict） | Dict 或 Tuple |
| `check_provider(name)` | 连通性检查（旧返回签名，失败返回 `(False, 错误, 0)`） | Tuple[bool, Optional[str], int] |
| `check_provider_detailed(provider_id)` | 返回真实模型数、错误和 `HealthStatus`，支持熔断恢复 | ProviderCheckResult |
| `check_model(provider_name, model_id, timeout)` | 单模型最小化探测，timeout 仅作用于本次请求 | ModelCheckResult |
| `resolve_provider_name(name, feature)` | 解析 "default" 为实际实例 id（带粘性缓存） | str |
| `get_default_provider_id(feature)` | 默认实例解析结果（不抛异常） | Optional[str] |
| `close()` | 关闭所有提供商连接 | None |
| `config` | 配置管理器 | LLMConfig |
| `available_providers` | 支持的适配器类型列表（`PROVIDER_REGISTRY` 的键，如 minimax/siliconflow/glm/ollama/openai/openai-compatible，非已配置实例 id） | List[str] |

`chat`、`stream_chat`、`async_chat`、`async_stream_chat` 和 `embed` 的
`**kwargs` 可以接收 `session_id`、`turn_id` 和 `request_id`。其中前两项关联
Session/Turn，后一项用于传入调用方生成的逻辑请求 ID。调用未传入时由 Request
Runtime 自动生成。`async_stream_chat` 被调用方提前关闭时仍会持久化取消状态。

### 5.1.1 Request Runtime 与 Analytics

每次同步、异步、流式、Embedding、图像生成和语音合成调用都会进入 Request
Runtime。逻辑请求使用 `request_id`，每次实际发送尝试使用独立的 `attempt_id`。
请求和 Attempt 写入 `data/llm_requests.db`，失败、取消、无 Usage 和流式中断均保留
记录。`LLMAnalytics` 只读查询 Session、Turn、Request 和日聚合数据。

`LLMUsage` 遵循 `None` 表示未知、`0` 表示明确为零的语义。缓存、Reasoning、费用
和来源字段不使用当前配置回填历史请求，详情见
[LLM Request 与 Usage 契约](../core/llm-provider/request-usage-contract.md)。

### 5.2 异常类

**文件**: `core/llm/exceptions.py`

| 异常类 | 说明 |
|--------|------|
| `LLMException` | 基础异常类 |
| `ConfigurationError` | 配置错误 |
| `AuthenticationError` | 认证错误 |
| `APIError` | API 调用错误 |
| `RateLimitError` | 速率限制 |
| `ModelNotSupportedError` | 模型不支持 |
| `ConnectionError` | 连接错误 |
| `TimeoutError` | 超时错误 |
| `InvalidRequestError` | 无效请求 |
| `StreamingError` | 流式输出错误 |

### 5.3 LLMPluginService（插件开发者主入口）

**文件**: `core/llm/plugin_service.py`（显式继承 `core/interfaces/i_llm_service.py` 的 `ILLMService`）

推荐通过 `PluginServices.llm_facade`（DI 注入）或 `get_llm_plugin_service()` 获取。

| 方法 | 说明 | 返回值 |
|------|------|--------|
| `create_conversation(system_prompt?, provider?, model?, metadata?)` | 创建对话 | str (conv_id) |
| `send_message(conv_id, content, images?, model?, provider?, ...)` | 同步发送消息（model/provider 为临时覆盖，不改会话绑定） | str (回复内容) |
| `stream_send_message(conv_id, content, callback?, model?, provider?, ...)` | 流式发送消息 | str (回复内容) |
| `chat(messages, provider?, model?, ..., session_id?, turn_id?)` | 直接 chat（无对话状态），可关联 Session/Turn | ChatResponse |
| `stream_chat(messages, callback, provider?, ..., session_id?, turn_id?)` | 流式 chat（无对话状态），callback 签名为 `(chunk: str, done: bool)` | str (完整文本) |
| `chat_with_tools(messages, provider?, model?, max_turns?, ..., session_id?, turn_id?)` | 工具调用循环，可让同一 Turn 关联多次模型请求 | ToolChatResult |
| `chat_with_tools_stream(messages, callback, provider?, ..., session_id?, turn_id?)` | 流式工具调用（tool_calls 从聚合响应提取，多轮循环正常执行） | ToolChatResult |
| `get_tool_executor()` | 获取工具调用执行器 | ToolCallExecutor |
| `get_shared_tool_registry()` | 获取共享工具注册表 | ToolRegistry |
| `embed(texts, provider?, model?)` | 向量嵌入 | List[EmbeddingResponse] |
| `generate_image(prompt, provider?, model?, size?, quality?, session_id?, turn_id?)` | 图像生成并写入 Request Runtime | ImageResult |
| `text_to_speech(text, provider?, model?, voice?, session_id?, turn_id?)` | 文本转语音并写入 Request Runtime | AudioResult |
| `list_providers()` | 列出所有 Provider 实例信息（不含 api_key） | List[ProviderInfo] |
| `get_models(provider="default")` | 获取单实例模型列表 | List[ModelInfo] |
| `resolve_provider_id(provider)` | 解析 "default" 为实际实例 id | str |
| `get_default_provider_id(feature="chat")` | 默认实例解析结果（不抛异常） | Optional[str] |
| `get_usage_stats(conversation_id?)` | 获取用量统计（conversation_id 不存在时返回 None） | Optional[UsageStats] |
| `validate_provider(provider)` | 验证 Provider 配置 | Tuple[bool, str] |
| `last_stream_response` (property) | 最近一次流式请求的聚合响应 | Optional[ChatResponse] |
| `last_stream_metrics` (property) | 首 token、总耗时和中断原因（按线程隔离） | Dict[str, Any] |
| `request_timeout` / `request_id` / `session_id` / `turn_id`（kwargs） | 请求级超时、逻辑请求 ID 和 Session/Turn 关联，不改变共享 Provider 配置，重试复用逻辑请求 ID | 按调用生效 |

> 已移除：`get_provider` / `get_all_providers` / `get_raw_provider` / `get_cached_models` / `get_available_providers` / `load_image_as_base64`（后者迁至 `utils/image_utils.py`）。

详细文档: [LLM Provider API 参考](../core/llm-provider/api-reference.md)

### 5.4 ConversationManager

**文件**: `core/llm/conversation_manager.py`

| 方法 | 说明 | 返回值 |
|------|------|--------|
| `create_conversation(system_prompt?, provider?, model?, metadata?)` | 创建对话 | str (conv_id) |
| `get_conversation(conv_id)` | 获取对话 | Optional[Conversation] |
| `list_conversations()` | 列出所有对话 | List[Conversation] |
| `delete_conversation(conv_id)` | 删除对话 | bool |
| `get_usage_stats(conv_id?)` | 获取用量统计（conv_id 不存在时返回 None） | Optional[UsageStats] |

### 5.5 用量与会话持久化

**文件**: `core/llm/usage_record_store.py`、`core/llm/usage_sqlite_store.py`、`core/llm/conversation_sqlite_store.py`

| 接口 | 说明 | 返回值 |
|------|------|--------|
| `UsageRecordStore.record(record)` | SQLite 事务追加用量，写失败显式抛出 | None |
| `UsageRecordStore.get_records(...)` | 按时间、Provider、模型、会话和分页查询 | List[UsageRecord] |
| `UsageRecordStore.aggregate(...)` | 按 Provider、模型或日期聚合 | Dict |
| `UsageRecordStore.flush(timeout=2.0)` | 冲刷 SQLite 或旧 JSON 兼容队列，超时不伪报成功 | None |
| `UsageRecordStore.flush_detailed(timeout=2.0)` | 返回成功、未落盘数和错误信息 | FlushReport |
| `ConversationStore.create_conversation(conversation)` | 创建或更新会话元数据 | None |
| `ConversationStore.import_conversations(conversations)` | 单事务批量迁移旧会话，失败整体回滚 | None |
| `ConversationStore.append_turn(conversation_id, turn)` | 在事务中更新统计并追加完整轮次 | WriteReceipt |
| `ConversationStore.load_conversations()` | 恢复全部会话及有序消息 | Dict[str, Conversation] |
| `ConversationStore.delete_conversation(conversation_id)` | 删除会话及级联消息 | bool |
| `ConversationStore.flush()` | WAL 被动检查点和快速完整性检查 | None |
| `ConversationStore.close()` | 关闭数据库连接 | None |

### 5.6 ToolCallExecutor / ToolRegistry

**文件**: `core/llm/tool_call_executor.py`

| 组件 | 方法/属性 | 说明 |
|------|---------|------|
| `ToolRegistry` | `register(name, description, parameters, handler)` | 注册工具 |
| `ToolRegistry` | `register_typed(definition)` | 类型化注册（`ToolDefinition` 入参，内部转发 `register`） |
| `ToolRegistry` | `unregister(name)` | 注销工具 |
| `ToolRegistry` | `get_handler(name)` | 获取工具处理器（callable） |
| `ToolRegistry` | `get_tools()` | 获取所有工具定义列表 |
| `ToolCallExecutor` | `chat_with_tools(messages, provider?, model?, max_turns?, ...)` | 工具调用循环，返回 `ToolChatResult` |
| `ToolCallExecutor` | `chat_with_tools(..., stream, stream_callback)` | 流式工具调用，返回 `ToolChatResult` |

### 5.7 MCPManager

**文件**: `core/mcp/manager.py`

| 方法 | 说明 |
|------|------|
| `get_mcp_manager()` | 获取 MCPManager 全局单例 |
| `start_server(transport=None)` | 启动 MCP Server（None 时使用配置默认值） |
| `stop_server()` | 停止 MCP Server |
| `is_server_running()` | Server 是否运行中 |
| `get_server_url()` | 返回 HTTP Server 地址 |
| `update_server_config(config)` | 更新 Server 配置 |
| `get_config()` | 获取当前 MCP 配置 |
| `get_server_config()` | 获取当前 Server 配置 |
| `get_server()` | 获取 MCPHostServer 实例 |
| `get_client_manager(tool_registry)` | 获取 MCPClientManager |
| `connect(config, tool_registry)` | 连接外部 MCP Server，返回 server_id |
| `disconnect(server_id)` | 断开外部 MCP Server |
| `list_connected_servers()` | 已连接 server_id 列表 |
| `list_remote_tools(server_id)` | 列出外部 Server 工具 |
| `add_remote_server(config)` | 添加外部 MCP Server 配置 |
| `remove_remote_server(server_id)` | 移除外部 MCP Server 配置 |
| `sync_plugin_tool(plugin_id, method_name, description, parameters)` | 同步插件工具到 MCP 系统 |
| `remove_plugin_tool(plugin_id, method_name)` | 从 MCP 系统移除插件工具 |
| `get_bridge()` | 获取 MCPBridge 实例 |
| `shutdown()` | 关闭所有资源 |

### 5.8 MCPClientManager

**文件**: `core/mcp/client.py`

| 方法 | 说明 |
|------|------|
| `connect(config)` | 同步连接外部 MCP Server |
| `disconnect(server_id)` | 断开连接 |
| `list_connected_servers()` | 列出已连接 server_id |
| `list_tools(server_id)` | 列出指定 Server 工具（注册进 ToolRegistry 时的命名空间前缀为 `mcp__{server_id}__{tool_name}`，双下划线） |
| `get_connection(server_id)` | 获取指定连接的信息 |
| `shutdown()` | 关闭所有连接 |

### 5.9 MCPBridge

**文件**: `core/mcp/bridge.py`

| 方法 | 说明 |
|------|------|
| `sync_plugin_api_to_mcp_server()` | 将所有已注册插件 API 同步到 MCP Server（Server 启动时调用） |
| `sync_new_plugin_tool(plugin_id, method_name, description, parameters)` | 同步单个新注册的插件工具到 MCP Server |
| `remove_plugin_tool(plugin_id, method_name)` | 从 MCP Server 注销一个插件工具 |
| `get_synced_tool_count()` | 返回已同步的工具数量 |

### 5.10 MCPHostServer

**文件**: `core/mcp/server.py`（基于 FastMCP，封装 `mcp` Python SDK）

| 方法/属性 | 说明 |
|------|------|
| `add_tool(name, description, parameters, plugin_id, method_name)` | 动态注册一个 MCP 工具 |
| `remove_tool(name)` | 注销一个 MCP 工具 |
| `run_stdio()` | 启动 stdio 传输的 MCP Server（阻塞当前线程） |
| `run_http()` | 启动 HTTP 传输的 MCP Server（后台线程） |
| `stop()` | 停止 Server |
| `is_running` | Server 运行状态（property） |
| `registered_tools` | 返回所有已注册工具的映射（property） |

默认监听 `127.0.0.1:8765`；对外暴露时务必启用 Bearer token 鉴权（`MCPHostServer` 内置中间件）。

### 5.11 IMCPTool

**文件**: `core/mcp/plugin_interface.py`（插件开发者接口）

| 属性/方法 | 说明 |
|-----------|------|
| `mcp_tool_name` | 工具名称（property） |
| `mcp_tool_description` | 工具描述（property） |
| `mcp_tool_parameters` | JSON Schema 参数定义（property） |
| `async mcp_invoke(**kwargs)` | 执行工具逻辑（必须为 async） |

> **⚠️ 当前未自动注册**：当前版本 `PluginManager` / `MCPBridge` 尚未实现对 `IMCPTool` 子类的自动扫描与注册。继承 `IMCPTool` 不会自动将工具暴露到 MCP Server；详见 `docs/core/mcp/overview.md §7.2` 与 `docs/core/plugin-system/plugin-development.md §2.3.5`。

### 5.12 IMCPClient

**文件**: `core/mcp/plugin_interface.py`（预留接口）

> 注意：接口定义为 async 方法，但 `MCPClientManager` 实现为**同步方法**（内部通过 `asyncio.run_coroutine_threadsafe` 调用异步 SDK），调用时请勿加 `await`。

| 方法 | 说明 |
|------|------|
| `async connect(config)` | 连接到外部 MCP Server，返回 server_id |
| `async disconnect(server_id)` | 断开连接 |
| `list_connected_servers()` | 返回已连接 server_id 列表（同步） |
| `list_tools(server_id)` | 列出指定 Server 工具（同步） |

---

## 6. 多语言（i18n）API

详细机制（语言文件约定、回退链、UI 入口）：[多语言（i18n）子系统概述](../core/i18n/overview.md)

### 6.1 LanguageManager

**文件**: `core/i18n/language_manager.py`（单例，`get_language_manager()` 访问器；模块级 `tr()` 便捷函数等价于 `get_language_manager().tr(...)`）

| 方法/信号 | 说明 | 返回值 |
|------|------|--------|
| `tr(group, key, /, **params)` | 框架文案取词（当前语言 → 默认语言 → `ERROR_TEXT`；`params` 为 `{name}` 命名占位符参数） | str |
| `current_language()` | 当前生效的语言代码 | str |
| `default_language()` | 开发者设定的默认语言（`DEFAULT_LANGUAGE = "zh"`，用户不可修改） | str |
| `available_languages()` | 框架可用语言代码列表（扫描 `ui/text/*.xml`） | List[str] |
| `language_display_name(code)` | 语言显示名（该语言文件 `common/language.self_name`，缺失时返回代码本身） | str |
| `set_language(code)` | 切换当前语言（实时生效 + 持久化 + 发射 `language_changed`；不可用语言拒绝） | bool |
| `register_plugin_texts(plugin_id, plugin_dir, declared_default=None)` | 注册插件语言包（由 PluginManager 调用） | bool |
| `unregister_plugin_texts(plugin_id)` | 注销插件语言包（热卸载时调用） | None |
| `plugin_available_languages(plugin_id)` | 插件提供的语言代码列表 | List[str] |
| `plugin_has_catalog(plugin_id)` | 插件是否提供了语言包 | bool |
| `plugin_language_override(plugin_id)` | 插件当前语言覆盖（None = 跟随框架） | Optional[str] |
| `set_plugin_language(plugin_id, code)` | 设置/清除插件语言覆盖（code 为 None 清除；发射 `plugin_language_changed`） | bool |
| `effective_plugin_language(plugin_id)` | 插件有效语言（用户覆盖 → 框架当前语言 → 插件默认语言） | str |
| `set_plugin_declared_default(plugin_id, language)` | 登记插件声明的默认语言（由 PluginManager 调用） | None |
| `plugin_tr(plugin_id, group, key, /, **params)` | 插件文案取词（供 PluginI18nFacade 调用；无语言包时返回键名） | str |
| `language_changed` | 信号 `Signal(str)`：框架当前语言变化 | — |
| `plugin_language_changed` | 信号 `Signal(str, str)`：插件有效语言变化（插件 UUID, 新语言） | — |

### 6.2 ILocalizationFacade（插件取词门面）

**文件**: `core/interfaces/i_localization.py`（实现：`core/i18n/facade.py` 的 `PluginI18nFacade`，经 `PluginServices.localization` 注入，绑定插件 UUID）

| 方法 | 说明 | 返回值 |
|------|------|--------|
| `tr(group, key, /, **params)` | 取插件文案（有效语言 → 插件默认语言 → `ERROR_TEXT`；无语言包时返回键名本身） | str |
| `current_language()` | 本插件当前有效语言代码 | str |
| `available_languages()` | 本插件提供的语言代码列表 | List[str] |
| `has_catalog()` | 本插件是否提供了语言包 | bool |

### 6.3 底层组件

| 符号 | 文件 | 说明 |
|------|------|------|
| `TextCatalog` | `core/i18n/catalog.py` | 单语言文案目录（frozen dataclass）：`has`/`get`/`group_names`/`key_count` |
| `load_catalog(path)` | `core/i18n/loader.py` | 解析语言 XML 为 TextCatalog；缺失/解析失败返回 None（记 ERROR） |
| `CatalogCache(text_dir)` | `core/i18n/loader.py` | 目录级惰性加载缓存（`available_languages`/`get` 含负缓存/`invalidate`） |
| `resolve_language_code(requested, available)` | `core/i18n/fallback.py` | 语言代码解析（精确 → 主语言子码 `zh-TW`→`zh` → None） |
| `lookup_template(chain, group, key)` | `core/i18n/fallback.py` | 按优先级链查找模板 |
| `format_template(template, params, context)` | `core/i18n/fallback.py` | `str.format` 容错注入（失败返回原始模板） |
| `ERROR_TEXT` | `core/i18n/fallback.py` | 默认语言也缺键时的显式错误文案常量 |
| `I18nSettingsStore` | `core/i18n/settings_store.py` | `config/i18n.json` + `config/plugin_languages.json` 读写（schema v1，原子写，损坏备份重建） |
| `DEFAULT_LANGUAGE` | `core/i18n/settings_store.py` | 开发者设定的默认语言常量（`"zh"`） |
| `PluginTextRegistry` | `core/i18n/plugin_registry.py` | 插件语言包注册表（register/unregister/has_catalog/languages_of/catalog_of 等） |
| `resolve_i18n_field(value, language, default_language=DEFAULT_LANGUAGE)` | `core/i18n/ixplugin_i18n.py` | IXPlugin.json 的 name/description 多语言字段解析（纯字符串原样返回；字典按 目标语言 → 默认语言 → 字典首值） |

---

## 7. 常用代码片段

### 7.1 获取核心单例

```python
# 插件管理器
plugin_manager = PluginManager()
# 或
plugin_manager = get_plugin_manager()

# 数据提供者
data_provider = DataProvider()

# 后台任务管理器
task_manager = BackgroundTaskManager()

# LLM 提供者
llm_provider = get_llm_provider()

# LLM 插件服务层（推荐）
llm_service = get_llm_plugin_service()

# MCP 管理器
mcp_manager = get_mcp_manager()

# 语言管理器
language_manager = get_language_manager()
```

### 7.2 创建插件 Widget

```python
# 获取插件
plugin = plugin_manager.get_plugin_by_id("plugin-uuid")

# 获取 Widget（带缓存）
widget = plugin.get_widget(parent=parent_widget, data_provider=data_provider)
```

### 7.3 数据操作

```python
# 存储数据
data_provider.set_plugin_data(
    plugin_id,
    "key",
    value,
    DataNamespace.PRIVATE
)

# 读取数据
value = data_provider.get_plugin_data(
    plugin_id,
    "key",
    DataNamespace.PRIVATE,
    default="default_value"
)
```

### 7.4 发布/订阅

```python
# 订阅
# callback 签名: callback(target_plugin_id, key, old_value, new_value)
def my_callback(plugin_id, key, old_value, new_value):
    print(f"数据变更: {key} 从 {old_value} 变为 {new_value}")

data_provider.subscribe(
    subscriber_id="my-plugin",
    target_plugin_id="target-plugin",
    target_key="status",
    callback=my_callback
)

# 发布（namespace 默认为 DataNamespace.PUBLIC）
data_provider.publish(
    publisher_id="my-plugin",
    key="status",
    value="new_status"
)
```

### 7.5 跨插件调用

```python
# 获取目标插件 ID
target_id = plugin_manager.get_plugin_id_by_name("目标插件名称")

# 调用方法
result = plugin_manager.call_plugin_method(
    caller_id="my-plugin",
    plugin_id=target_id,
    method_name="method_name",
    param1="value1",
    param2="value2"
)
```

### 7.6 注册后台任务

```python
# 同步任务（立即在主线程执行）
task_id = task_manager.register_sync_task(
    plugin_id="my-plugin",
    name="同步任务",
    func=my_function,
    callback=my_callback,
    args=(arg1, arg2)
)

# 异步任务（在线程池中执行）
task_id = task_manager.register_async_task(
    plugin_id="my-plugin",
    name="后台任务",
    func=my_function,
    callback=my_callback,
    args=(arg1, arg2)
)

# 定时任务
task_id = task_manager.register_scheduled_task(
    plugin_id="my-plugin",
    name="定时任务",
    func=periodic_function,
    interval=60
)
```

---

## 8. 抽象接口层 API

### 8.1 概述

`core/interfaces/` 目录定义了框架的抽象接口层，将插件开发 API 与内部实现解耦。插件应该通过这些接口与核心服务交互，而非直接依赖具体实现。

详细概述：[接口层概述](../core/interfaces/overview.md)

### 8.2 IPlugin（插件接口）

**文件**: `core/interfaces/i_plugin.py`

与 `core/interfaces/i_plugin.py` 一致（`core/plugin/plugin_interface.py` 保留向后兼容）。

### 8.3 IPluginInfo（插件信息接口）

**文件**: `core/interfaces/i_plugin_info.py`

与 `core/interfaces/i_plugin_info.py` 一致（`core/plugin/plugin_info_interface.py` 保留向后兼容）。

### 8.4 IDataProvider（数据提供者接口）

**文件**: `core/interfaces/i_data_provider.py`

| 方法 | 说明 |
|------|------|
| `register_plugin(instance_id, plugin_type)` | 注册插件实例 |
| `unregister_plugin(instance_id)` | 注销插件实例 |
| `get_active_instance(plugin_type)` | 获取活跃插件实例 ID |
| `set_active_instance(instance_id)` | 设置活跃插件实例 |
| `get_plugin_data(instance_id, key, namespace, default)` | 获取插件数据 |
| `set_plugin_data(instance_id, key, value, namespace, notify)` | 设置插件数据（notify 默认为 True） |
| `get_all_plugin_data(instance_id, namespace)` | 获取插件所有数据 |
| `subscribe(subscriber_id, target_plugin_id, target_key, callback)` | 订阅数据变化，callback 签名 `(target_plugin_id, key, old_value, new_value)` |
| `unsubscribe(subscriber_id, target_plugin_id=None)` | 取消订阅，target_plugin_id 为 None 时取消所有订阅 |
| `publish(publisher_id, key, value, namespace)` | 发布数据变化 |
| `save_asset(plugin_id, filename, content)` | 保存资源文件（content 为 bytes） |
| `get_asset_path(relative_path)` | 获取资源绝对路径 |
| `load_asset(relative_path)` | 加载资源文件 |
| `get_plugin_assets_dir(plugin_id)` | 获取插件资源目录 |
| `clear_cache()` | 清除缓存，下次读取时重新从磁盘加载 |
| `load_data(force_reload=False)` | 从磁盘加载数据到缓存 |
| `save_data()` | 将当前缓存数据保存到磁盘 |
| `get_all_plugins()` | 获取所有插件信息 |
| `get_plugin_info(instance_id)` | 获取指定插件信息 |
| `reset_all_data()` | 重置所有数据（慎用！） |

### 8.5 ITaskManager（任务管理器接口）

**文件**: `core/interfaces/i_task_manager.py`

| 方法 | 说明 |
|------|------|
| `register_sync_task(plugin_id, name, func, callback, args, kwargs)` | 注册同步任务 |
| `register_async_task(plugin_id, name, func, callback, args, kwargs)` | 注册异步任务 |
| `register_scheduled_task(plugin_id, name, func, interval, callback, args, kwargs)` | 注册定时任务 |
| `register_scheduled_task_factory(plugin_id, func, callback)` | 注册定时任务工厂 |
| `restore_scheduled_tasks(plugin_id)` | 恢复定时任务 |
| `enable_scheduled_task(task_id)` | 启用定时任务 |
| `disable_scheduled_task(task_id)` | 禁用定时任务 |
| `unregister_scheduled_task(task_id)` | 注销定时任务 |
| `register_long_running_task(plugin_id, name, func, callback, stop_callback, status_callback, auto_restart, args, kwargs)` | 注册长期任务 |
| `register_long_running_task_factory(plugin_id, func, callback, stop_callback, status_callback, restore_callback)` | 注册长期任务工厂 |
| `restore_long_running_tasks(plugin_id)` | 恢复长期任务 |
| `stop_long_running_task(task_id, delete_from_storage)` | 停止长期任务 |
| `get_long_running_tasks(plugin_id)` | 获取长期任务列表 |
| `get_task(task_id)` | 获取任务 |
| `get_tasks_by_plugin(plugin_id)` | 获取插件所有任务 |
| `get_all_tasks()` | 获取所有任务 |
| `get_task_status(task_id)` | 获取任务状态 |
| `get_scheduled_tasks(plugin_id)` | 获取定时任务列表 |
| `cancel_task(task_id)` | 取消任务 |
| `clear_completed_tasks(plugin_id)` | 清理已完成任务 |
| `shutdown()` | 关闭任务管理器，释放所有资源 |

### 8.6 ILLMService（LLM 插件服务接口）

**文件**: `core/interfaces/i_llm_service.py`（取代已删除的 `i_llm_facade.py`；`LLMPluginService` 显式继承）

所有 `provider` 参数语义为**实例 id**，取 `"default"`（`DEFAULT_PROVIDER`）时由底层按功能维度解析为默认实例。

| 方法 | 说明 |
|------|------|
| `chat(messages, provider, model, temperature, max_tokens, tools, session_id, turn_id)` | 同步聊天，返回 `ChatResponse` |
| `stream_chat(messages, callback, provider, model, ..., session_id, turn_id)` | 流式聊天（同步），`callback` 签名为 `(chunk: str, done: bool) -> None`，返回完整文本 `str` |
| `embed(texts, provider, model)` | 文本嵌入，返回 `List[EmbeddingResponse]` |
| `create_conversation(system_prompt, provider, model, metadata)` | 创建新对话，返回对话 ID |
| `send_message(conv_id, content, images, temperature, max_tokens, model, provider)` | 同步发送消息（model/provider 临时覆盖），返回内容 `str` |
| `stream_send_message(...)` | 流式发送消息，返回完整内容 `str` |
| `get_conversation(conv_id)` | 获取对话对象 |
| `list_conversations()` | 列出所有对话 |
| `delete_conversation(conv_id)` | 删除对话 |
| `get_tool_executor()` | 获取工具执行器 |
| `get_shared_tool_registry()` | 获取共享工具注册表 |
| `chat_with_tools(..., session_id, turn_id)` | 带工具调用的对话，返回 `ToolChatResult` |
| `chat_with_tools_stream(..., session_id, turn_id)` | 流式工具调用对话，返回 `ToolChatResult` |
| `generate_image(..., session_id, turn_id)` | 图像生成，返回 `ImageResult` |
| `text_to_speech(..., session_id, turn_id)` | 语音合成，返回 `AudioResult` |
| `list_providers()` | 列出所有 Provider 实例信息，返回 `List[ProviderInfo]` |
| `get_models(provider="default")` | 获取单实例模型列表，返回 `List[ModelInfo]` |
| `resolve_provider_id(provider)` | 解析实例引用为实际实例 id |
| `get_default_provider_id(feature="chat")` | 默认实例解析结果（不抛异常） |
| `get_usage_stats(conv_id)` | 获取用量统计（conv_id 不存在时返回 None，返回 Optional[UsageStats]） |
| `validate_provider(provider)` | 验证 Provider 配置 |
| `last_stream_response` (property) | 最近一次流式请求的聚合响应 |

### 8.7 PluginServices（插件服务封装）

**文件**: `core/interfaces/plugin_services.py`

详细文档：[接口层概述](../core/interfaces/overview.md)

`PluginServices` 是一个数据类（dataclass），将插件所需的核心服务聚合到一个对象中，通过依赖注入传递给插件。插件通过 `services.data_provider`、`services.task_manager` 等属性访问服务。

| 属性 | 类型 | 说明 |
|------|------|------|
| `data_provider` | `DataProvider` | 数据提供者实例（失败时为 `None`） |
| `task_manager` | `BackgroundTaskManager` | 后台任务管理器实例（失败时为 `None`） |
| `llm_facade` | `ILLMService` | LLM 服务实例（实际为 `LLMPluginService` 单例） |
| `logger` | `ILogger` | 日志管理器实例（`LoggerManager` 实现） |
| `mcp_manager` | `MCPManager` | MCP 管理器实例（可能为 `None`） |
| `mcp_client` | `MCPClientManager` | MCP 客户端管理器实例（可能为 `None`） |
| `font_manager` | `FontManager` | 字体管理器实例（`core/font`，始终注入） |
| `localization` | `ILocalizationFacade` | 多语言取词门面（`core/i18n` 的 `PluginI18nFacade`，绑定插件 UUID，始终注入） |
| `observability` | `PluginObservability` | 绑定插件身份的健康、指标与关联上下文门面，始终注入；见[可观测性文档](../core/observability/overview.md) |

### 8.8 ILocalizationFacade（插件多语言取词接口）

**文件**: `core/interfaces/i_localization.py`（通过 `core/interfaces/__init__.py` 重导出）

插件多语言取词门面抽象接口，方法表见 §6.2；机制详见 [多语言（i18n）子系统概述](../core/i18n/overview.md)。

### 8.9 ILogger（日志接口）

**文件**: `utils/i_logger.py`（通过 `core/interfaces/__init__.py` 重导出）

详细文档：[ILogger 接口文档](../core/interfaces/ilogger.md)

| 方法 | 说明 |
|------|------|
| `debug(name, message)` | 记录调试日志 |
| `info(name, message)` | 记录信息日志 |
| `warning(name, message)` | 记录警告日志 |
| `error(name, message)` | 记录错误日志 |
| `critical(name, message)` | 记录严重错误日志 |

> 注意：ILogger 接口的所有方法均包含 `name` 参数（调用方模块名），与 LoggerManager 的日志方法保持一致。

---

## 9. 相关文档

- [文档索引](../README.md)
- [DataProvider 概述](../core/data-provider/overview.md)
- [DataProvider API 参考](../core/data-provider/api-reference.md)
- [后台任务概述](../core/background-task/overview.md)
- [后台任务 API 参考](../core/background-task/api-reference.md)
- [LLM Provider 概述](../core/llm-provider/overview.md)
- [LLM Provider API 参考](../core/llm-provider/api-reference.md)
- [插件系统概述](../core/plugin-system/overview.md)
- [多语言（i18n）子系统概述](../core/i18n/overview.md)
