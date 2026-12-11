# 模块依赖关系

> InstructionX 项目各模块之间的依赖关系和职责说明

---

## 1. 模块依赖图

```mermaid
graph TB
    subgraph Entry ["入口"]
        MAIN[main.py 应用入口]
    end

    subgraph UI ["UI 层"]
        UKTH[ui/uikit_theme.py + InstructionX_UIKit<br/>UIKit 主题系统]
        MW[ui/main_window.py<br/>InstructionXMainWindow]
        TB[ui/title_bar.py<br/>CustomTitleBar]
        SB[ui/skills_panel/skill_button.py<br/>SkillButton]
        SP[ui/skills_panel/panel.py<br/>SkillsPanel]
        WA[ui/work_area/work_area.py<br/>WorkArea]
        GPI[ui/dialog/github_plugin_install_dialog.py<br/>GitHubPluginInstallDialog]
        UPD[ui/dialog/update_dialog.py<br/>UpdateDialog]
    end

    subgraph Core ["核心层"]
        PM[core/plugin/manager.py<br/>PluginManager 单例]
        DP[core/data/data_provider.py<br/>DataProvider 单例]
        BTM[core/task/background_task.py<br/>BackgroundTaskManager 单例]
        IPlugin[core/interfaces/i_plugin.py<br/>IPlugin]
        GInst[core/plugin/github_plugin_installer.py<br/>GitHubPluginInstaller]
        FUC[core/framework_update/<br/>Release 检查与更新启动]
    end

    subgraph MCP ["MCP 层"]
        MCPM[MCPManager 单例<br/>core/mcp/manager.py]
        MCPH[MCPHostServer<br/>core/mcp/server.py]
        MCPC[MCPClientManager<br/>core/mcp/client.py]
        MCPB[MCPBridge<br/>core/mcp/bridge.py]
        MCPM --> MCPH
        MCPM --> MCPC
        MCPB --> MCPH
        MCPB --> PM
        MCPC --> TR
    end

    subgraph LLM ["LLM 层"]
        LLMS[core/llm/plugin_service.py<br/>LLMPluginService 单例<br/>插件开发者入口]
        LLMP[core/llm/llm_provider.py<br/>LLMProvider 单例<br/>LLM 核心层]
        RUNTIME[core/llm/request_runtime.py<br/>RequestRuntime]
        RSTORE[core/llm/request_record_store.py<br/>RequestRecordStore]
        TR[ToolRegistry<br/>core/llm/tool_call_executor.py]
        LLMS --> LLMP
        LLMP --> RUNTIME
        RUNTIME --> RSTORE
        LLMS --> TR
    end

    subgraph Plugins ["插件层"]
        PLUGIN[plugin/ + custom_plugin/]
    end

    MAIN --> MW
    MW --> TB
    MW --> SP
    MW --> WA
    SP --> SB
    MW --> DP
    MW --> UKTH
    MW --> GPI
    MW --> UPD
    UPD --> FUC
    UPD --> BTM
    GPI --> GInst
    GInst --> PM
    SP --> PM
    PM --> IPlugin
    IPlugin --> PLUGIN
    PLUGIN --> PM
    PLUGIN --> DP
    PLUGIN --> BTM
    PLUGIN --> LLMS
    PLUGIN --> MCPM
```

---

## 2. 核心模块职责

### 2.1 PluginManager

**文件**: `core/plugin/manager.py`

**职责**:
| 功能 | 说明 |
|------|------|
| 插件加载 | 扫描 `plugin/` 和 `custom_plugin/` 目录 |
| 实例管理 | 维护插件实例注册表 |
| API 注册 | 自动扫描 `information.py` 获取方法描述，再扫描 `service.py` 获取实现，注册为可调用 API |
| 跨插件调用 | `call_plugin_method()` 方法路由 |
| 顺序管理 | 支持自定义插件显示顺序 |
| MCP 工具同步 | `_notify_mcp_new_tools()` / `_notify_mcp_remove_tools()` 自动同步插件 API 到 MCP 层 |

**关联兼容性模块**：`framework_compatibility.py` 负责把 `compatible_framework_versions` 与当前 `APP_VERSION` 比较；`package_discovery.py` 和 `github_plugin_installer.py` 将结果附加到本地候选、仓库详情及逐 Tag Release；`ui/dialog/plugin_compatibility.py` 统一展示声明和未验证确认。依赖方向为 UI → 安装器/包识别 → 兼容性评估器 → `PluginVersion` / `core/version.py`，不反向影响插件启动加载。

**关键属性**:
```python
self._official_plugins: List[IPlugin]      # 官方插件列表
self._thirdparty_plugins: List[IPlugin]    # 第三方插件列表
self._plugin_registry: Dict[str, IPlugin]   # UUID -> 插件实例
self._plugin_name_to_id: Dict[str, str]    # 插件名 -> UUID 映射
self._api_registry: Dict[str, PluginAPI]   # UUID -> API 信息
self.config_manager: PluginConfigManager  # 插件顺序配置管理器
```

### 2.2 DataProvider

**文件**: `core/data/data_provider.py`

**职责**:
| 功能 | 说明 |
|------|------|
| 数据持久化 | SQLite（WAL）默认后端（`data/data.db`）；JSON 应急回退（`INSTRUCTIONX_DATAPROVIDER_BACKEND=json`，原子写入） |
| 插件注册 | 插件实例 ID 管理 |
| 命名空间 | PRIVATE / PUBLIC 数据隔离 |
| 发布/订阅 | 插件间数据变更通知 |
| 资源管理 | 插件资源文件存储 |

**关键属性**:
```python
self.data_dir: Path              # 数据目录
self._cache: Dict                # 内存缓存
self._subscriptions: Dict        # 订阅表
self.assets_dir: Path            # 资源目录
self.temp_file: Path             # 原子写入临时文件路径（仅 JSON 应急后端使用）
```

### 2.3 BackgroundTaskManager

**文件**: `core/task/background_task.py`

**职责**:
| 功能 | 说明 |
|------|------|
| 同步任务 | `register_sync_task()` 立即执行 |
| 异步任务 | `register_async_task()` 线程池执行 |
| 定时任务 | `register_scheduled_task()` 定时调度 |
| 任务恢复 | 应用重启后恢复定时任务 |
| 长期任务 | `register_long_running_task()` 持续运行，支持自动重启 |
| 状态更新 | `update_long_running_task_status()` 更新长期任务状态 |
| 优雅关闭 | `shutdown()` 安全关闭任务管理器 |

**关键属性**:
```python
self._executor: ThreadPoolExecutor           # 线程池
self._running_tasks: Dict                    # 运行中的任务
self._scheduled_task_factories: Dict         # 定时任务工厂
self._long_running_task_factories: Dict      # 长期任务工厂
self._storage: TaskStorage                   # 任务持久化存储
self._scheduler: TaskScheduler              # 任务调度器（轻量生命周期占位，实际调度由 _check_scheduled_tasks() daemon 线程 + SchedulerCallback 完成）
self._stop_event: threading.Event           # 优雅关闭事件
self._is_shutdown: bool                     # 关闭标志
```

**关键方法**:
```python
register_long_running_task()       # 注册长期任务
update_long_running_task_status()  # 更新长期任务状态
shutdown()                         # 安全关闭任务管理器
```

### 2.4 框架更新子系统

**文件**: `core/framework_update/`、`ui/dialog/update_dialog.py`

| 功能 | 说明 |
|------|------|
| Release 检查 | `FrameworkUpdateChecker` 经 `GitHubApiClient.list_all_releases()` 完整读取 Release，包含 Pre-release、排除 Draft |
| 时间线展示 | `UpdateDialog` 按发布时间倒序展示全部 Release，标记最新发布与当前版本 |
| 后台任务 | 用户点击菜单后由 `BackgroundTaskManager` 执行一次检查，回调封送到 UI 线程 |
| 更新启动 | `FrameworkUpdateLauncher` 校验更高版本和 Git 本地修改，调用外部安装向导升级指定 Tag |

依赖方向：主窗口 → UpdateDialog → FrameworkUpdateChecker / FrameworkUpdateLauncher → GitHubApiClient / 原生 Setup；该子系统不向插件暴露公共接口。

### 2.5 原生 Setup 子系统

**文件**: `setup/`、`core/plugin/setup_dependency_cli.py`

| 功能 | 说明 |
|------|------|
| 原生界面 | Rust `app.rs` / `workspace.rs` 实现六类页面、四语言偏好、二次确认、Activity 区域与后台结果轮询 |
| 操作执行 | `operations.rs` 统一交互与 CLI 的操作请求、后台工作线程、步骤/结果事件及 `logs/tui_setup.log` 持久日志 |
| 系统信息 | `system/` 在 Windows 使用 WMI，macOS 使用原生工具，Linux 使用 proc/sys 与系统命令 |
| 安装与升级 | `github.rs` 读取 Release；`actions.rs` 负责版本校验、暂存、备份、覆盖与回滚 |
| 环境管理 | `uv.rs` 处理包列表、更新/移除、uv 安装与环境重建 |
| 插件管理 | `plugins.rs` 读取清单；框架 CLI 逐插件安装依赖并复用安装器检查更新 |
| 桌面入口 | `shortcuts.rs` 创建 Windows `.lnk`、macOS `.app`、Linux `.desktop` 无窗口入口 |
| 发布 | 开发者本机构建 Windows x64/ARM64，验证 PE 架构与 CLI；`tools/setup/` 随包保存二进制与 SHA256，启动器只负责本地选择，GitHub Actions 不构建 Setup |

依赖方向：薄启动器 → 原生 Setup → GitHub / uv / 框架插件 CLI。GUI 更新弹窗仅通过 `FrameworkUpdateLauncher` 调用原生 Setup CLI，不再依赖 PowerShell。

### 2.6 可选插件宿主与外部 Watchdog

**文件**: `core/plugin_host/`、`core/external_watchdog.py`、`core/process_control.py`

| 模块 | 依赖方向与职责 |
|---|---|
| `protocol.py` | 仅依赖标准库，定义版本化长度帧和严格 JSON-RPC 契约 |
| `runtime.py` | 在子进程中复用 PluginManager 与 ApplicationLifecycle，不复制插件注入/注册规则 |
| `supervisor.py` | 主进程持有子进程、 writer/monitor/reader，实施有界调用、代际防重放、有限重启和熔断 |
| `proxy.py` | 将无 UI Service/API 方法转换为结构化 RPC，不代理 Qt 或对象引用 |
| `external_watchdog.py` | 独立读取显式心跳，通过 ProcessControl 仅操作配置 PID；无设备控制依赖 |

`PluginHost` 不被 `PluginManager` 默认创建，因此通用桌面依赖图不变。子进程拥有独立单例和 DataProvider 连接，跨进程缓存与发布订阅不自动共享。

---

## 3. 单例模式使用

### 3.1 单例列表

项目中有 **13 个单例或模块级共享存储实例**（11 个核心 + 2 个内部）：

| 类名 | 文件 | 用途 |
|------|------|------|
| **PluginManager** | `core/plugin/manager.py` | 插件管理 |
| **DataProvider** | `core/data/data_provider.py` | 数据管理 |
| **BackgroundTaskManager** | `core/task/background_task.py` | 任务调度 |
| **LLMProvider** | `core/llm/llm_provider.py` | 大语言模型核心层和 Request Runtime 入口 |
| **LLMConfig** | `core/llm/config.py` | LLM Provider 实例配置（schema v2 + 变更订阅） |
| **UsageRecordStore** | `core/llm/usage_record_store.py` | LLM 用量记录持久化（默认 data/llm_usage.db；旧 JSON 仅迁移/兼容） |
| **RequestRecordStore** | `core/llm/request_record_store.py` | Request/Attempt/Session/Turn 独立 SQLite WAL 持久化（data/llm_requests.db） |
| **LLMPluginService** | `core/llm/plugin_service.py` | LLM 插件服务层（插件开发者入口） |
| **MCPManager** | `core/mcp/manager.py` | MCP 协议协调器（Server + Client 管理） |
| **FontManager** | `core/font/manager.py` | 字体子系统（安装/卸载/系统回退解析） |
| **LanguageManager** | `core/i18n/language_manager.py` | 多语言子系统（QObject 取词/切换/每插件覆盖） |
| **TaskStorage** | `core/task/task_storage.py` | 任务数据持久化（BackgroundTaskManager 内部使用，内部单例） |
| **LoggerManager** | `utils/logging_tools.py` | 日志管理（框架内部使用，内部单例） |

### 3.2 单例实现模式

```python
class PluginManager:
    _instance = None
    _initialized = False

    def __new__(cls):
        """确保只有一个实例"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        """只初始化一次"""
        if PluginManager._initialized:
            return

        # 初始化代码...
        PluginManager._initialized = True
```

### 3.3 使用方式

```python
# 无需传入参数，直接获取实例
manager = PluginManager()           # 返回全局唯一实例
provider = DataProvider()          # 返回全局唯一实例
task_mgr = BackgroundTaskManager() # 返回全局唯一实例
llm_provider = get_llm_provider() # 返回 LLMProvider 全局唯一实例
llm_svc = get_llm_plugin_service() # 返回 LLMPluginService 全局唯一实例（推荐插件使用）
```

---

## 4. 模块间通信

### 4.1 直接调用

```mermaid
graph LR
    PM[PluginManager] <--> P[插件]
    DP[DataProvider] <--> P
    BTM[BackgroundTaskManager] <--> P
    LLMS[LLMPluginService] <--> P
    LLMS --> LLMP[LLMProvider]
    MCPM[MCPManager] <--> P
    MCPM --> LLMS
```

### 4.2 发布/订阅

```mermaid
sequenceDiagram
    participant A as 插件 A (发布者)
    participant DP as DataProvider
    participant B as 插件 B (订阅者)

    A->>DP: publish()
    DP->>DP: 查找订阅者
    DP-->>B: 回调函数
    B->>B: 处理变更
```

### 4.3 API 调用

```mermaid
sequenceDiagram
    participant A as 插件 A (调用者)
    participant PM as PluginManager
    participant B as 插件 B (提供者)

    A->>PM: call_plugin_method()
    PM->>B: 路由并执行方法
    B-->>PM: 返回结果
    PM-->>A: 返回结果
```

### 4.4 依赖注入（PluginServices）

`core/interfaces/plugin_services.py` 中定义了 `PluginServices` 数据类，PluginManager 通过 `_create_plugin_services(plugin_id)` 创建并通过构造器参数注入到各插件中：

```python
@dataclass
class PluginServices:
    llm_facade: "ILLMService"                       # LLM 服务（必需字段，实际注入 LLMPluginService 单例）
    data_provider: "DataProvider"               # 数据服务（必需字段）
    task_manager: "BackgroundTaskManager"       # 任务服务（必需字段）
    logger: "ILogger"                           # 日志服务（必需字段）
    mcp_manager: "MCPManager" = field(default=None)       # MCP Server 管理器
    mcp_client: "MCPClientManager" = field(default=None)  # MCP Client 管理器
    font_manager: "FontManager" = field(default=None)     # 字体管理器（core/font，无降级保护、始终注入）
    localization: "ILocalizationFacade" = field(default=None)  # 多语言取词门面（绑定插件 UUID，无降级保护、始终注入；实现 PluginI18nFacade）
    observability: "PluginObservability" = field(default=None)  # 插件健康、指标与关联上下文门面
```

新版插件通过 `self._services` 访问服务，旧版插件可通过直接导入单例兼容访问。

---

## 5. 数据存储结构

> 注意：DataProvider 默认使用 SQLite（`data/data.db` + WAL）持久化插件数据。以下 `data.json` 格式仅在使用环境变量 `INSTRUCTIONX_DATAPROVIDER_BACKEND=json` 切换到 JSON 应急后端时生效。

### 5.1 data.json（JSON 应急后端格式）

```json
{
    "plugins": {
        "plugin-uuid-1": {
            "type": "TaskManager",
            "active": true,
            "private": {
                "internal_config": {}
            },
            "public": {
                "shared_data": {}
            }
        }
    },
    "active_instances": {
        "TaskManager": "plugin-uuid-1"
    }
}
```

### 5.2 tasks.json

```json
{
    "tasks": {
        "task-uuid-1": {
            "task_id": "task-uuid-1",
            "plugin_id": "plugin-uuid",
            "name": "任务名称",
            "status": "completed",
            "result": {},
            "created_at": "2026-01-01T00:00:00",
            "finished_at": "2026-01-01T00:01:00"
        }
    },
    "scheduled_tasks": {
        "scheduled-uuid-1": {
            "task_id": "scheduled-uuid-1",
            "plugin_id": "plugin-uuid",
            "name": "定时任务",
            "func_name": "MyService.my_scheduled_func",
            "interval": 60,
            "enabled": true,
            "last_run": "2026-01-01T00:00:00",
            "next_run": "2026-01-01T00:01:00"
        }
    },
    "long_running_tasks": {
        "long-running-uuid-1": {
            "task_id": "long-running-uuid-1",
            "plugin_id": "plugin-uuid",
            "name": "Web服务",
            "func_name": "MyService.my_long_running_func",
            "enabled": true,
            "auto_restart": true,
            "current_status": "running",
            "error": null,
            "created_at": "2026-01-01T10:00:00",
            "last_started_at": "2026-01-01T10:00:05",
            "restart_count": 0
        }
    }
}
```

---

### 5.3 llm_requests.db

LLM 请求级数据使用独立的 SQLite WAL 数据库 `data/llm_requests.db`，与旧的
`data/llm_usage.db` 和会话数据库分开。核心表为 `request_records`、
`request_attempts`、`session_records` 和 `turn_records`。请求开始时立即写入
Request，重试写入新的 Attempt，终态更新原记录。该数据库不保存完整提示词、API
Key 或 Authorization Header，配置替换不会改变进行中请求的配置快照。

---

## 6. 依赖方向

```mermaid
graph TD
    MAIN[main.py] --> MW[InstructionXMainWindow]
    MAIN[main.py] -.-> BTM[BackgroundTaskManager<br/>单例]

    MW --> SP[SkillsPanel]
    MW --> WA[WorkArea]
    MW --> PM[PluginManager<br/>单例]
    MW -.->|按需对话框| LLMS[LLMPluginService<br/>单例]
    MW --> DP[DataProvider<br/>单例]
    MW -.-> BTM

    SP --> PM
    WA --> PM

    PM -.->|插件加载| PL[插件层]
    PM -.->|创建并注入| PS[PluginServices<br/>DI 容器]
    PS -.->|llm_facade| LLMS
    DP -.->|数据存储| PL
    BTM -.->|任务调度| PL
    LLMS --> LLP[LLMProvider<br/>单例]
    LLP --> RUNTIME[RequestRuntime]
    RUNTIME --> RSTORE[RequestRecordStore]
    LLMS -.->|LLM 调用| PL

    PL --> IPlugin[IPlugin 接口]
    MCPM[MCPManager<br/>core/mcp/manager.py<br/>单例] --> MCPH[MCPHostServer<br/>core/mcp/server.py]
    MCPM[MCPManager] --> MCPC[MCPClientManager<br/>core/mcp/client.py]
    MCPC[MCPClientManager] --> TR[ToolRegistry<br/>tool_call_executor.py]
    MCPC -.->|间接依赖| LLMS2[LLMPluginService<br/>单例<br/>通过 ToolRegistry]
    PM2[PluginManager<br/>单例] -.->|创建并注入| PS2[PluginServices<br/>DI 容器]
    PS2 -.->|llm_facade| LLMS2
    PS2 -.->|"mcp_manager"| MCPM
    PS2 -.->|"mcp_client"| MCPC
```

**依赖规则**:
- 入口层（main.py）直接持有 BackgroundTaskManager 的生命周期管理（初始化 + shutdown）
- UI 层依赖核心层
- 核心层尽量减少相互依赖，但部分核心模块存在直接依赖关系（如 BackgroundTaskManager 依赖 TaskStorage，PluginManager 依赖 PluginConfigManager）
- 插件依赖核心层（通过接口、直接调用单例或通过 PluginServices DI 容器）
- LLM 层：插件通过 `LLMPluginService` 访问 LLM 能力（推荐），`LLMPluginService` 内部委托 `LLMProvider`；每次真实调用由 `RequestRuntime` 生成 Request/Attempt 并写入 `RequestRecordStore`
- 数据通过 DataProvider 存储

---

## 相关文档

- [系统架构概述](overview.md)
- [可观测性与框架事件](../core/observability/overview.md)
- [原生 Setup / TUI](../tui-setup.md)
- [插件系统概述](../core/plugin-system/overview.md)
- [GitHub 插件安装器](../core/plugin-system/plugin-installer.md)
- [DataProvider 概述](../core/data-provider/overview.md)
- [LLM Provider 概述](../core/llm-provider/overview.md)
- [后台任务概述](../core/background-task/overview.md)
- [后台任务 API 参考](../core/background-task/api-reference.md)
- [后台任务存储](../core/background-task/task-storage.md)
- [MCP 协议模块概述](../core/mcp/overview.md)
- [完整 API 参考](../api/full-reference.md)
