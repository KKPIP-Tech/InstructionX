# AGENTS.md — InstructionX

> 本文件面向 AI 编码代理，介绍项目背景、结构、构建/测试方式与开发约定。所有信息以当前代码为准。
>
> **职责范围**：本文件约束的 Agent 只负责 **InstructionX 框架本身**的开发（`core/`、`ui/`、`utils/`、`workers/`、`scripts/`、`test/` 等框架代码），**不负责 `plugin/` 和 `custom_plugin/` 目录下的插件代码开发**——不修改、不重构这两个目录中的代码（阅读其实现以理解框架被如何使用除外）。

## 项目概述

**InstructionX** 是一个基于 **PySide6** 的**插件式桌面应用框架**（应用型项目，不作为库分发），支持：

- 插件热加载 / 热卸载，GitHub 插件一键安装
- 原生 Setup（Rust + Ratatui，Windows/macOS/Linux）：四语言偏好、系统总览、安装/修复/升级、环境与插件管理、无窗口快捷方式；后台操作、Activity 步骤/结果反馈与 `logs/tui_setup.log` 持久日志
- 手动检查框架更新（「编辑 → 设置 → 关于」触发，完整 GitHub Release 时间线含 Pre-release、当前版本定位、用户确认后按 Tag 升级；不自动检查）
- 多厂商 LLM 集成（MiniMax、SiliconFlow、智谱 GLM、Ollama、OpenAI 兼容接口等），多会话管理、工具调用自动化（ToolCallExecutor）、多模态、用量统计
- MCP 协议双向支持（内置 MCP Server 暴露插件 API；MCP Client 连接外部 MCP Server）
- SQLite WAL 数据持久化层（DataProvider）、后台任务系统（BackgroundTaskManager）
- InstructionX_UIKit 主题与组件体系（`ui/InstructionX_UIKit` 组件库：设计令牌 + light/dark/auto 全局主题，197 个 QWidget 组件 + 原生 Canvas/RHI 图表引擎 + 蓝图节点图 + 仿 VS Code 代码编辑器 + 完整 Iconoir 图标库）、字体管理器（`core/font` 子系统：字体安装/卸载/预览/系统字体回退，UIKit 另行注册内置 MiSans，只读展示）
- 多国语言（i18n）支持（`core/i18n` 子系统：XML 语言文件 + 回退链取词、界面语言实时切换、每插件语言覆盖；日志文案保持中文不国际化）

- 应用标识：`InstructionX - CE`（组织名 `KKPIP-Tech`），当前版本 **Alpha 1.1.4**
- **框架版本号单一来源为 `core/version.py` 的 `VERSION` 常量**（pyproject 通过 AST 静态读取，修改版本只改这里）
- **Setup 对外基础版本号单一来源为 `setup/src/version.rs` 的 `SETUP_VERSION`**：格式 `YYYYMMDD-NN`（当天打包序号从 `01` 起），当前为 `20261114-01`；完整构建版本自动追加平台和架构，如 `20261114-01.win.x86_64` / `20261114-01.win.aarch64`，界面标题、`--version` 和 `--state` 均显示完整版本，与框架版本独立
- 平台：**Windows 10/11 与 macOS（Cocoa）**，Python **>= 3.14**
- 许可证：**GNU AGPL v3（或更高版本）+ §7 附加条款（署名与品牌标识保留 §7b、商标不授权 §7e）+ 双重许可**（闭源 SaaS、嵌入第三方商业产品、第三方服务后端、白标、批量捆绑销售需商业授权），详见 `LICENSE`
- 项目主要语言（代码注释、文档、提交信息）：**中文**

## 技术栈与依赖

| 依赖 | 用途 |
|------|------|
| PySide6 == 6.12.0 | Qt GUI 框架与 Qt Canvas Painter（直接 Canvas / QRhi） |
| requests >= 2.32 / aiohttp >= 3.14.5 | HTTP / 异步 HTTP（aiohttp 设安全最低版本） |
| mcp >= 1.30.0, < 2 | MCP 协议（FastMCP） |
| meteorjson[orjson] >= 3.13.0, < 4 | SQLite 后端的 JSON 序列化，兼容 orjson API 的临时安全替代包。`orjson` extra 为随包旧版 Setup 二进制提供导入兼容层 |
| matplotlib >= 3.11.1 | 用量统计与 UIKit MarkdownView LaTeX 公式渲染（math_render 异步渲染中枢）使用；旧用量面板图表曾使用，现用量面板已改用 UIKit 原生图表引擎 |
| packaging | 插件依赖版本检查 |
| qrcode[pil] >= 7.4 | InstructionX_UIKit 组件库 QRCodeView 组件依赖 |
| numpy >= 2.0 | InstructionX_UIKit 图表引擎依赖（alpha-v1.0.3 起在模块导入期即依赖）：大规模数据的紧凑存储、向量化降采样与坐标映射、分层采样金字塔 |
| pyobjc-framework-Cocoa >= 11.0 | 仅 macOS（`sys_platform == "darwin"` 条件依赖）：运行时设置 Dock 栏应用图标（`utils/macos_dock_icon.py`） |

- 依赖单一来源是 `pyproject.toml` 的 `[project].dependencies`；`requirements.txt` 与其保持同步（供 `uv pip install -r requirements.txt` / `pip install -r requirements.txt` 直接安装使用），**改依赖时两处都要改**。
- 环境管理使用 **uv**（存在 `uv.lock`、`.python-version`、`.venv/`）。
- 传递依赖安全下限记录在 `pyproject.toml` 的 `[tool.uv].constraint-dependencies`，只约束解析结果，不扩大公开运行依赖。

## 构建与运行命令

```powershell
# 安装依赖（uv 虚拟环境）
uv venv
uv pip install -r requirements.txt

# 运行应用（推荐入口，自动按 uv.lock 同步环境后启动）
uv run main.py

# 或直接运行
.venv\Scripts\python.exe main.py
```

- 入口：`main.py` → `ui.main_window.InstructionXMainWindow`，退出时关闭 `BackgroundTaskManager`。
- 首次运行自动创建 `data/` 和 `config/` 目录。
- **没有 lint / format 配置**（无 ruff/black/mypy/pre-commit），遵循现有代码风格即可。

## 测试

测试框架为 **pytest**（配置在 `pyproject.toml` 的 `[tool.pytest.ini_options]`）。

> **分支约定**：pytest 测试代码仅存在于 **`test` 分支**，`dev` 分支为纯开发分支、不含测试代码（详见「框架开发流程与注意事项 → 分支约定」）。

```powershell
# 安装测试依赖
pip install -e ".[test]"     # pytest>=9.0.3, pytest-qt, pytest-mock, pytest-cov, pytest-asyncio

# 运行测试（与 CI 一致）
python -m pytest test/ -q --tb=short -p no:cacheprovider
```

- 约定：`testpaths = ["test"]`，文件 `test_*.py`、类 `Test*`、函数 `test_*`。
- 已声明 marker：`slow`、`integration`、`ui`（`--strict-markers` 开启，自定义 marker 必须先注册）。
- **分支中的测试数量**：`dev` 分支的 `test/` 仅保留 `test/core/data/test_data_provider.py` 作为 CI 冒烟基线；完整 pytest 套件在 `test` 分支维护，合入后不得仍按 dev 的单文件数量判断测试覆盖。现有测试约定：中文 docstring、`tmp_path` fixture、测试单例类时需重置 `XxxManager._instance = None`。
- UI 测试不配置 offscreen 平台，CI 跑在 `windows-latest` 上使用真实 GUI。
- 项目还有一类**独立验证脚本**（非 pytest，放在 `scripts/`，用 `.venv\Scripts\python.exe scripts\<name>.py` 直接运行）：
  - `smoke_*.py`：核心链路无网冒烟测试（LLM、task、utils、i18n、字体管理、插件管理：安装/升级/降级/卸载/分组、本地插件包自动识别与插件集一次安装、包外文件兜底备份）；`smoke_setup_wizard.py` 针对原生 Setup（随包二进制、薄启动器与项目外工作目录、独立操作项、Activity/CLI 进度与持久日志、原生 CLI、兼容参数与 dry-run 安全）；`smoke_framework_update.py` 针对框架 Release 时间线、当前版本定位与指定 Tag 更新命令；`smoke_uikit_sync.py` 校验 UIKit 来源、版本、Qt 运行库、文件摘要、图标、着色器与 MiSans 注册，`smoke_uikit_canvas.py` 以真实窗口和 Win32 客户区抓图验证 Canvas/RHI/raster 后端、趋势图 Tooltip 与最终帧
  - `smoke_shortcuts.py` 在隔离的真实主窗口核对原有四键、当前页面保存、插件操作、连续键和错误续键。
  - `smoke_github_key_combo.py`：真实 GitHub 安装对话框弹层回归，验证选项 visualRect 不重叠、统一项高和显示后重排；
  - `smoke_github_keychain.py`：macOS Security.framework 与 GitHubKeyManager 真实保存链路（独立测试 service，覆盖 Unicode、纯十六进制 Token、原生类型桥接、读写替换删除、写后校验及 QApplication/QThread GUI 主线程编组；非 macOS 验证 DPAPI 工厂分支）；`smoke_github_private.py`：GitHub 多 Key、私有识别与重新绑定无网冒烟；`smoke_github_private_live.py` 读取本机测试 PAT/私有仓库环境变量，执行真实安装与 Release 下载，临时数据只写入 `temp/`
  - `check_i18n_completeness.py`：语言文件完整性校验（默认语言必须覆盖源码全部 `tr()` 调用，缺键 exit 1；其他语言缺键/孤立键 WARNING；支持 `--text-dir`/`--src-dir`/`--plugin-root`）
  - `screenshot_*.py`：对话框截图对比脚本（输出到 `scripts/screenshots/`）
  - `_mcp_smoke*.py`：真实 MCP SDK 冒烟测试（各 100 次 stdio/HTTP 重连及清理门禁）
  - `validate_plugin_contracts.py`：公开签名、依赖注入、官方插件生命周期和旧格式兼容验证
  - `fault_inject_foundation.py`：故障矩阵、回环网络故障和 100 次恢复；`--quick` 用于 PR 快速门禁
  - `soak_foundation.py`：仅限用户在基准机通过专用命令手动触发的混合负载长稳，禁止 pytest 或 CI/CD 启动；默认预热 300 秒，周期输出内存、句柄、队列、p95/p99 与错误日志并检查全部资源峰值；本次实际执行约 7.04 小时并经开发者确认接受，未完成命令指定时长时保持 NOT_RUN
  - `demo_*.py`：功能演示脚本
- **Setup 是 Rust + Ratatui + Crossterm 原生程序**（`setup/` crate，Windows/macOS/Linux 源码实现），TUI 不得使用 Python、PowerShell 或 Bash 编写；`setup.ps1` / `setup.sh` / `setup.bat` / `setup.command` 只按系统与架构选择 `tools/setup/` 随包二进制，不下载 Setup。改动后必须运行 `cargo fmt --check`、`cargo clippy --locked --all-targets -- -D warnings`、`cargo test --locked` 和 `scripts/smoke_setup_wizard.py`；Rust 集成测试放在 `test` 分支。当前只在开发者本机构建并随包 Windows x64/ARM64，macOS 资产为未来选项；发布前必须更新这两个二进制与 `SHA256SUMS`。
- 另外，`scripts/` 下有 4 个 `test_*.py` 文件属 UI 验证脚本（`test_debug_cluster_framework_api_demo.py`、`test_long_running_task.py`、`test_model_edit_sync.py`、`test_provider_switch_rendering.py`），命名虽似 pytest 测试，但不在 `testpaths = ["test"]` 的收集范围内，需直接运行。

## CI / 部署

- 唯一工作流：`.github/workflows/test.yml`，任意分支 push、所有 PR、手动触发及每周一定时触发；Windows + Python 3.14 执行 `uv.lock` 校验、锁定依赖安装、OSV 审计、完整 pytest（真实 GUI）和快速故障/契约门禁；长稳负载只允许用户通过专用命令手动触发，禁止 pytest 或任何 CI/CD 任务启动。**不在 GitHub Actions 构建或发布 Setup 原生二进制**。
- `.github/dependabot.yml` 每周检查 Python 与 GitHub Actions 依赖，安全更新按组创建 PR。
- 框架以源码方式直接运行；`tools/setup/` 中 Windows x64/ARM64 的预编译 Setup 随源码提交并自动包含在 GitHub Release 源码压缩包中，Windows 用户无需安装 Rust 或等待二次下载。

## 框架开发流程与注意事项（重要）

> 本节规范 **InstructionX 框架本身**（`core/`、`ui/`、`utils/` 等）的迭代开发流程，适用于所有框架级改动。插件开发请遵循 `AGENTS-for-PLUGIN-DEV.md`。

### 分支约定（重要）

- **`dev` 分支为纯开发分支**：只包含框架源代码，**不允许提交测试代码**（`test/` 目录内容）。
- **测试代码仅存在于 `test` 分支**：所有 pytest 测试代码在 `test` 分支上编写与维护。
- 在 `dev` 上开发时若需运行测试，可切换到 `test` 分支或将测试分支的测试代码合入本地验证，但**不要把测试代码提交进 `dev`**。
- `main` 为发布分支，不直接开发。
- **当前例外**：`test/core/data/test_data_provider.py` 作为 CI 冒烟基线暂存于 `dev` 分支（CI 工作流直接运行 `pytest test/`，依赖该文件存在）；其余测试代码仍只允许在 `test` 分支。待 CI 流程调整后该文件迁回 `test` 分支。

### 版本号与发布说明

- **禁止擅自修改程序版本号**：`core/version.py` 的 `VERSION` 只能由开发者明确指示后修改，任何开发任务都不得顺带变更版本号；
- **发布说明生成**：当开发者将 `dev` 分支提交（合并）到 `main` 分支时，应在提交完成后于**根目录**生成两份发布说明文档，供开发者提交 PR 时书写 Describe 使用：
  1. **本次提交说明**：上一次提交到 `main` 与本次提交之间的全部程序改动、功能改动；
  2. **累计发布说明**：上一次发布 Tag 到本次提交之间的全部程序改动、功能改动；
- 两份文档都**必须注明上一次发布 Tag 的名称**；内容按功能模块分类归纳，使用中文，突出用户可感知的功能变化与重要的内部改动。

### 插件接口兼容性（重要）

- 面向插件的公开接口（`core/interfaces/` 中的 `IPlugin`、`IPluginInfo`、`PluginServices`，以及 `PluginManager`、`DataProvider`、`LLMPluginService`、`MCPManager` 等暴露给插件的 API、插件文件结构约定、自动注册机制）**必须保持良好的向后兼容性**；
- **任何影响插件兼容性的修改**（接口签名变更、行为语义变化、废弃旧 API、插件目录/文件约定调整等），必须先向开发者说明影响范围与迁移成本，**征得开发者同意后方可实施**；
- 确需演进接口时，优先采用新增接口/参数默认值/兼容层等方式平滑过渡，避免直接破坏既有插件。
- **历史 UIKit Alpha 破坏性升级例外**：经开发者明确批准，alpha-v1.0.4 不保留旧 UIKit 兼容 shim；旧 UIKit 插件须按 `docs/ui/uikit-migration-alpha-v104.md` 适配。当前 alpha-v1.0.5 按上游原生行为解析区域图与内置 `start` 节点。区域图由调用方传入 `geo.regions`，内置规格按语言逐次生成，详见 `docs/utils/uikit-theme.md`。历史例外不放宽上述框架核心公共接口的兼容要求，也不授权修改 `plugin/` 或 `custom_plugin/` 下的代码。

### 临时文件约定

- 开发过程中产生的**所有临时文件**（调试脚本、试验代码、中间产物、临时数据等）必须存放在根目录 **`temp/`** 目录下，不得散落在项目其他目录；
- `temp/` 已加入 `.gitignore`，**禁止提交**该目录内容；
- 验证完毕的临时文件应及时清理，正式代码与脚本应归入正式目录（如 `scripts/`、`test/`）。

### 开发流程（严格按序执行）

1. **第一性原则，禁止乱猜**：
   - 不臆测需求、不凭空假设实现细节；
   - 先对用户提出的问题/要求进行**总结归纳**，梳理出明确的目标与不确定点；
   - 存在歧义或信息不足时，**先向用户提问澄清**，确认无误后再动手。
2. **理解先行**：阅读 `docs/` 文档和相关程序代码，确认改动边界与受影响面。
3. **最小化改动**：仅修改/创建达成目标所必需的代码，不引入无关重构、不扩大改动范围。
4. **每完成一个小功能就立即测试该功能**：
   - 在 `dev` 分支完成功能后，先通过运行应用 / `scripts/smoke_*.py` 冒烟脚本做即时验证；
   - 为该功能编写或更新的 pytest 测试代码**提交到 `test` 分支**（遵循现有测试约定），并运行 `python -m pytest test/ -q --tb=short -p no:cacheprovider` 确保通过；
   - **修改既有测试**：如确有必要更新 `test` 分支中已有的测试程序，必须先向用户**说明修改目的与必要性**，获得认可后再执行；
   - **新增功能**：必须为其设计**完善的测试用例**（正常路径、边界条件、异常路径），不允许只写“跑通即可”的形式化测试；
   - **不允许**把多个功能堆在一起最后才测试，发现问题时无法定位是哪一个改动引入的。
5. **按功能颗粒度提交 Commit**：
   - 单个功能测试通过后即以**功能为颗粒度**提交一次 Commit，不积压多个功能一起提交；
   - **Commit 信息格式**（已经开发者确认，默认遵循，用户另有指示时从其指示）：
     - 格式为 `<type>(<scope>): <中文描述>`，例如 `feat(ui): 修复编辑模型类型后 Model List 不同步显示的问题`；
     - `type` 常用取值：`feat`（新功能）、`fix`（缺陷修复）、`docs`（文档）、`refactor`（重构）、`test`（测试）、`chore`（构建/脚本等杂项）；
     - `scope` 为受影响的模块（如 `ui`、`llm`、`mcp`、`plugin`、`data`、`task`、`scripts`），影响面较广时可省略；
     - 描述使用中文，简明说明改动内容，可在中文冒号后补充细节；
     - **是否在最前面使用自定义前缀**（如历史提交中的 `Major_Fix:` / `Framework_Fix:`）**必须在提交前询问用户确认**，不得自行决定使用或不使用；
   - 执行 `git commit` 等变更操作前必须获得用户确认。
6. **文档同步与交叉验证**：
   - 整体任务完成后，同步更新相关文档（`docs/`、`AGENTS.md`、docstring 等）；
   - 进行交叉验证：对照代码逐一核对文档描述，确保文档能**准确反映程序的实际设计与行为**。

### 代码设计硬性原则

- **严格遵循单一职责原则（SRP）**：一个类/函数只做一件事。新增功能优先考虑新建独立模块/类，而不是塞进现有类。
- **避免巨型类、巨型方法与巨型代码文件**：
  - **硬性限制：每个方法/函数禁止超过 40 行**；超过时必须按职责拆分为多个小方法；
  - 类承担过多职责时应按职责边界拆分为多个协作类；
  - **避免出现巨型代码文件**：单个 `.py` 文件只承载一个内聚的职责主题；文件明显臃肿时（如已接近千行、包含多个互不相关的类/功能块），应按职责拆分为同包下的多个模块文件，并在包级 `__init__.py` 中按需 re-export 保持外部引用稳定；
  - 修改现有代码时若发现目标类/方法/文件已经臃肿，不要继续往里加代码，先评估是否需要拆分。
- **该解耦的就要解耦**：
  - 模块间依赖通过 `core/interfaces/` 的抽象接口交互，不直接依赖具体实现；
  - UI 层不写业务逻辑，业务逻辑下沉到 core/ 或独立的 service 层；
  - 禁止用函数级 import 规避循环导入——出现循环导入说明职责划分有问题，应重新设计依赖方向（函数级 import 的唯一例外见「代码风格」一节，需开发者许可）。
- **避免深层嵌套（倒三角代码）**：
  - 代码嵌套层级**不得超过 3 层**（if/for/while/try 等累计计算）；
  - 善用卫语句（guard clause）提前返回、条件表达式、拆分小方法等手段消除“倒三角”式层层缩进的代码；
  - 复杂分支逻辑优先考虑查表（字典映射）、策略分发替代 if-elif 长链。
- **熟练运用软件工程设计模式**：
  - 根据场景妥善应用工厂模式、状态机、策略、注册表、观察者（发布订阅）、门面等经典设计模式，参考项目既有实践：`core/llm/providers/` 的 `PROVIDER_REGISTRY`（注册表/工厂）、`DataProvider` 的发布订阅、`LLMPluginService`（门面）、`ui/tray/` 的 TrayBackend 平台后端注册表/工厂；
  - 模式服务于解决问题，不为用模式而用模式；选择模式时优先考虑与项目现有实现的一致性。
- **完善且合理的错误处理机制**：
  - 不得使用裸 `except`、不得静默吞掉异常（`except: pass`）；捕获异常后必须处理或继续抛出，避免程序在异常状态下“带病运行”；
  - **不影响用户使用**：非致命错误不允许导致程序崩溃或卡死，需有降级/恢复路径；后台任务、工作线程中的异常必须捕获并妥善上报，不得跨线程抛出导致 UI 无响应；
  - **该弹窗的要弹窗**：直接影响用户当前操作结果的错误（如操作失败、配置错误、安装失败）必须通过对话框/通知明确告知用户，文案使用中文、说明原因与建议操作；
  - **该记日志的要记日志**：使用 `LoggerManager` 合理分级记录——DEBUG 调试细节、INFO 关键流程节点、WARNING 可自愈的异常、ERROR 影响功能的错误、CRITICAL 致命错误；日志必须包含上下文信息（模块、操作、关键参数），便于定位问题；
  - 弹窗与日志互为补充：面向用户的错误两者都要做（用户看到弹窗，开发者能从日志追溯）。
- **禁止魔法数**：
  - 程序中禁止出现无命名的魔法数字/魔法字符串（如硬编码的 `3000`、`"success"`、索引 `data[2]` 等）；
  - 所有有业务含义的字面量必须定义为**命名常量**（模块级常量、枚举、类常量），命名需表达其含义；
  - 可变的配置型数值（超时、重试次数、阈值、端口等）应进入配置而非硬编码；
  - 仅 `0`/`1`/`None`/空字符串等无语义字面量，以及含义自明的场景（如 `range(3)` 由常量名说明）可豁免。
- **良好的可读性与文档化**：
  - 命名自解释：变量/函数/类名准确表达用途，不使用无意义命名（`a`、`tmp1`、`do_it` 等）；
  - **类介绍**：每个类必须有 docstring，说明职责、设计意图与典型用法；
  - **方法解释**：公开方法与复杂私有方法必须有 docstring，说明功能、**参数**（类型与含义）、返回值、可能抛出的异常；
  - **程序注释**：复杂逻辑、非显而易见的决策、变通方案（workaround）必须有中文注释说明“为什么这样做”，而不是复述代码做了什么；
  - 注释/docstring 使用中文，与代码同步维护——代码变更时注释必须一并更新，禁止出现与代码不符的过期注释。
- **注重未来的可扩展性**：
  - 新能力优先以“可插拔”方式实现（注册表、接口、策略模式等），参考 `core/llm/providers/` 的 `PROVIDER_REGISTRY` 模式；
  - 不硬编码可变的业务参数（路径、超时、阈值等），该配置的进配置，无常量的定义为命名常量；
  - 对外暴露的接口保持向后兼容，破坏性变更需同步更新文档与调用方。

### Code Review 规范

进行 Code Review 时，除功能正确性外，必须重点检查以下方面：

- **文档与代码的一致性**：
  - 代码行为、接口、配置项、目录结构等发生变化时，检查对应文档（`docs/`、`README`、`AGENTS.md`、代码 docstring）是否同步更新；
  - 文档描述必须与实际程序行为保持一致，发现“文档说的是一套、代码做的是另一套”必须指出并修正；
  - 版本号、依赖清单等单一来源约束（`core/version.py`、`pyproject.toml` 与 `requirements.txt`）是否被破坏。
- **是否符合本文件的约束要求**：
  - 分支约定（测试代码不得进入 `dev` 分支）；
  - 代码设计硬性原则（SRP、方法 ≤ 40 行、嵌套 ≤ 3 层、无巨型文件、解耦、错误处理、可扩展性）；
  - 核心设计约定（单例模式、接口与实现分离、UI 线程封送）；
  - 插件接口兼容性（面向插件的公开接口不得被未经许可地破坏）。
- **是否符合编程规范**：
  - 代码风格（中文注释/docstring、type hints、import 置顶分组、无魔法数字）；
  - 可读性与文档化（命名自解释，类/方法 docstring 完整，参数与返回值说明准确）；
  - 安全注意事项（不泄露 API Key、MCP 鉴权、数据层向后兼容）；
  - 是否附带了对应的测试，且测试真实覆盖了本次改动。

### 修改既有代码时的注意事项

- 不破坏现有公共接口；必须修改接口时，更新**所有**调用方（用 Grep 全量检索确认）。
- 单例类保持 `XxxManager._instance` + `get_xxx()` 的既有模式，不要引入新的生命周期管理方式。
- 涉及 `data/`、`config/`、`logs/` 读写逻辑的改动必须保持向后兼容（SQLite 改表结构需新增 migration）。
- 重构只修复接口变化导致的错误，**不改变既有业务逻辑**，尤其不要改动测试中的断言语义。

## 代码组织

```
main.py                     # 应用入口
setup/                      # 原生 Setup · Rust crate（Ratatui + Crossterm，Windows/macOS/Linux）：
                            #   app/workspace 页面状态机、二次确认与 Activity 自动底部跟随；operations.rs 统一
                            #   交互/CLI 操作请求、后台执行、四语言结构化消息、子进程流式捕获与
                            #   logs/tui_setup.log 持久日志；
                            #   version.rs 日期版本、四语言偏好、系统总览、Release 安装/同版本修复/升级、
                            #   uv 包管理、逐插件依赖安装、插件列表与更新检查、无窗口快捷方式、兼容 CLI 与 dry-run；
                            #   Rust 集成测试仅放 test 分支；build_windows.ps1 在本机构建/交叉编译
                            #   Windows x64/ARM64、准备并校验 LLVM-MinGW、检查 PE 架构并更新 SHA256
tools/setup/                # 随源码包分发的 Windows x64/ARM64 原生 Setup 与 SHA256SUMS；
                            #   macOS 预编译资产为未来选项，本次不包含 macOS/Linux 二进制
setup.ps1 / setup.sh        # Windows / macOS / Linux 薄启动器：按系统与架构选择随包二进制，
                            #   通过 INSTRUCTIONX_PROJECT_ROOT 固定启动器所在项目根，不含 TUI
setup.bat / setup.command   # Windows / macOS 双击入口（只转发参数到薄启动器）
setup_text/                 # 旧版脚本向导的中英双语文案（保留作历史兼容；原生 TUI 使用内置四语言资源）
core/
  __init__.py               # PEP-562 惰性导出，避免 import core 时拉起 PySide6
  version.py                # VERSION 常量（版本单一来源）
  commands/                 # 桌面命令注册、工作区请求、按键冲突、设置草稿、私有存储与 Linux 桌面占用读取
  display_preferences.py    # 启动全屏、技能面板可见性及默认插件 ID，缺省普通窗口、显示面板且不自动打开插件，F11/F12 不回写
  application_lifecycle.py  # 应用关闭协调器：外部调用/任务/MCP/插件/LLM/存储/UI 顺序与全局截止期报告
  external_watchdog.py      # 独立 watchdog：严格心跳校验、仅执行显式退出/重启配置、Windows 有界终止
  process_control.py        # 跨平台进程存活与终止原语：Windows 原生退出码和等待句柄
  plugin_host/              # 可选关键插件进程隔离；默认 PluginManager 同进程加载路径不变
    protocol.py             # 版本化四字节长度帧 JSON-RPC、严格字段/ID/错误码与大小校验
    runtime.py              # 子进程运行时：复用既有插件加载/注入/API 注册与统一生命周期
    supervisor.py           # 有界 RPC、独立写入、心跳、累计重启预算、熔断、代际防重放与回收
    proxy.py                # 无 UI、可 JSON 序列化 Service/API 的动态代理（返回 RpcResult）
  interfaces/               # 抽象接口层：IPlugin、IPluginInfo、IDataProvider、ITaskManager、
                            #   ILLMService（i_llm_service.py，LLM 插件服务契约）、PluginServices（依赖注入容器）、
                            #   i_commands.py（可选 PluginServices.commands、保存与插件操作、异步回执）、
                            #   health.py（核心服务健康状态、错误码、快照与脱敏契约）
  plugin/                   # 插件系统核心
    manager.py              # PluginManager 单例：加载/注册插件、热重载（完整卸载旧实例）、
                            #   跨插件 API 注册、插件卸载（uninstall_plugin）、
                            #   插件分类移动（move_plugin_to_scope，官方 ↔ 第三方）、自定义分组与排序
    resource_cleanup.py     # 插件卸载资源回收与分步错误汇总
    service_health.py       # 按插件与能力聚合健康快照、错误分类、恢复建议与关联 ID
    plugin_identity.py      # 插件 UUID（优先 {插件目录}/.plugin_info.json，不可写时回退
                            #   data/plugin_identity/{插件目录名}.json；卸载时 delete() 清理）
    config_manager.py       # 插件显示顺序（config/plugin_order.json）
    plugin_registry.py      # 已安装插件注册表（config/plugin_registry.json：版本/来源/安装时间，
                            #   升级降级依据，老版本启动时自动回填）
    plugin_groups.py        # 用户自定义分组存储（config/plugin_groups.json schema v2：
                            #   官方/第三方分类下的分组定义 + 面板统一顺序（分组与未分组插件混排）；
                            #   PluginGroup + PluginGroupStore）
    plugin_version.py       # PluginVersion（如 release.1.0.0）、VersionType
    dependency_manager.py   # 插件 Python 依赖检查/自动安装（优先 uv，回退 pip）
    setup_dependency_cli.py # 原生 Setup 的无 GUI 后端：逐插件依赖安装、失败汇总与更新检查（JSON）
    github_plugin_installer.py  # 插件安装器：GitHub 一键安装（IXPlugin.json / IXRepo.json）、
                            #   本地 zip 安装（自动识别单插件/插件集，见 package_discovery.py）、
                            #   GitHub Release 升级/降级、版本关系检测与注册表登记
    package_discovery.py    # 本地插件包识别（纯文件系统）：包装层穿透、IXRepo.json 索引驱动、
                            #   递归扫描 IXPlugin.json、候选校验与去重、失败诊断
    plugin_backup.py        # 插件目录「包外文件」兜底：替换前检测插件目录内新包没有的文件，
                            #   整目录快照到 data/plugin_backup/{插件ID}/（每插件留最近 3 份）
  github/                   # GitHub 私有仓库访问子系统（不暴露给插件）
    credential.py           # GitHub PAT、Key 展示/验证状态、仓库可见性数据模型
    secret_vault.py         # 平台凭据后端工厂：Windows DPAPI、macOS Keychain（测试可注入内存后端）
    macos_keychain.py       # macOS Security.framework：SecItem* 原生读写/替换/删除，
                            #   NSNumber/NSString 类型桥接与对象生命周期管理；GUI 工作线程经
                            #   run_in_ui_thread_sync 编组主线程，配置保存 keychain:v1 引用并做写后校验
    key_store.py            # config/github_keys.json schema v1、原子写与损坏恢复
    key_manager.py          # 多 Key CRUD、默认 Key、身份验证、环境变量兼容
    api_client.py           # api.github.com 鉴权、仓库/Contents/Release/zipball
    source_binding.py       # 插件来源 Key 解析、重新绑定和失败不覆盖语义
  framework_update/         # 框架手动更新子系统（不暴露给插件）
    models.py               # GitHub Release / 检查结果模型、Release Tag 解析、时间线版本判断
    checker.py              # 完整分页读取已发布 Release（含 Pre-release、排除 Draft）、
                            #   按发布时间倒序排列并定位当前版本
    launcher.py             # 校验更高版本与 Git 已跟踪文件修改，调用原生 Setup 按 Tag 升级
  data/                     # 数据持久化层
    data_provider.py        # DataProvider 单例：PRIVATE/PUBLIC 双命名空间、发布订阅、兼容全量缓存、统一关闭；
                            #   正常点写不强制全库加载，单键 API 保持不变
    plugin_data_operations.py # PluginDataOperations：批量单事务写入、分页读取、COUNT 聚合
    errors.py               # DataProviderError 共享异常（data_provider re-export 保持兼容）
    event_dispatcher.py     # 每订阅者独立有界邮箱与 worker、三种背压策略、单调序号和分发指标
    sqlite_backend.py       # SQLite WAL 后端（默认），schema 迁移、批量事务、SQL 分页/聚合
  task/                     # 后台任务系统
    plugin_shutdown.py      # 限时等待任务并保留跨重载、跨启动恢复的定时计划
    background_task.py      # BackgroundTaskManager 单例：任务生命周期与兼容门面、全局截止期关闭
    executor_pools.py       # 长期/普通/高优独立有界执行池（4/2/32 worker）与工厂注入
    cancellation.py         # 协作取消令牌、取消结果、任务优先级与定时重入策略
    supervisor.py           # 提交/完成/拒绝、队列深度与单调时钟调度延迟指标
    task_model.py           # BackgroundTask / ScheduledTask / LongRunningTask 数据模型
    scheduler.py            # TaskScheduler（轻量生命周期占位）+ SchedulerCallback
    task_storage.py         # 任务状态持久化（data/tasks.json；save_data 返回 bool 回执，失败保留脏标记）
  llm/                      # LLM 框架
    llm_provider.py         # LLMProvider 单例：对话/流式/embedding/模型列表缓存、
                            #   adapter 分发、check_provider/check_model、配置版本惰性刷新、
                            #   refresh_all_models 按注册顺序逐个刷新并顺序写缓存（timeout 仅兼容保留）、
                            #   请求级 Runtime、Provider 生命周期租约和 Analytics 门面
    request_types.py        # LLMUsage、Request/Attempt、Session/Turn 和不可变配置快照
    request_runtime.py      # Request 生命周期、重试 Attempt、取消/中断收尾、Usage 归一化
    request_record_store.py # 独立 SQLite WAL 请求库：Request/Attempt/Session/Turn 持久化与查询
    analytics.py            # 请求级只读统计：Session/Turn/Request、日聚合和未知值语义
    provider_supervisor.py  # 单 worker 模型刷新、真实健康结果、失败熔断与半开恢复
    model_schema.py         # 统一模型 schema：capabilities 闭集/normalize_model_entry/
                            #   merge_model_entries 三路合并/infer_model_group
    instances.py            # Provider 实例 ID 与排序规则，旧编辑入口仍导出 generate_instance_id
    provider_draft.py / model_draft.py # 实例编辑快照、密钥归属、模型覆写，显式保存时检查同一实例冲突
    provider_probe.py       # 临时适配器检测草稿模型接口，健康检查经确认后独立发出最小对话或嵌入请求
    catalog/                # 提供商预设目录（随程序发布只读）：ProviderPreset/PROVIDER_PRESETS（5 家）、
                            #   COMPATIBLE_PRESETS（5 个兼容地址模板）、PRESET_MODELS、logos/、CUSTOM_ADAPTER="openai-compatible"
    plugin_service.py       # LLMPluginService 单例：插件侧门面（ILLMService 显式实现，
                            #   会话管理、工具调用、list_providers/get_models、定价热更新）
    tool_call_executor.py   # ToolRegistry（register/register_typed）+ ToolCallExecutor
                            #   （工具调用多轮循环返回 ToolChatResult，默认 max_turns=5，支持复用 Turn）
    conversation_manager.py # 会话生命周期、每会话串行轮次与增量消息计数
    conversation_sqlite_store.py # 会话与消息 SQLite 单事务迁移、按轮次提交与写回执
    usage_record_store.py   # 用量持久化门面：默认 SQLite、旧 JSON 兼容与结构化冲刷
    usage_sqlite_store.py   # 用量 SQLite 增量事务、JSON 批量迁移与完整性检查
    providers/              # 适配器注册表（PROVIDER_REGISTRY 键为 adapter 家族）+ 各厂商实现
                            #   + OpenAICompatibleProvider（自定义 OpenAI 兼容兜底适配器）
    config.py / secure_keys.py  # ProviderConfig（实例：preset_id/adapter/order）/ LLMConfig 单例
                            #   （config/llm_providers.json schema v2 + v1→v2 迁移备份、变更订阅/version）、
                            #   API Key 混淆存储
  mcp/                      # MCP 协议
    manager.py              # MCPManager 单例：start_server / connect、MCPShutdownReport 汇总清理异常
    server.py               # MCPHostServer（FastMCP，默认 127.0.0.1:8765；非回环无 token 失败关闭、
                            #   Host 白名单、按客户端限流、TLS、停止超时禁止假成功）
    client.py               # 连接外部 MCP Server，工具注册进 ToolRegistry；shutdown 返回清理错误元组
    connection_actor.py     # 单连接唯一 coroutine owner：同一 Task 进出 AsyncExitStack、串行调用、超时关闭
    client_support.py       # MCP Client 可选依赖导入与检查
    async_cleanup.py        # Server/Client 自有事件循环遗留 Task 的取消与等待
    bridge.py               # 插件 API 注册表 ↔ MCP Server 双向同步（exposed_plugins 白名单失败关闭）
  observability/            # 本地可观测性（无外部监控运行前提）
    context.py              # CorrelationContext 与 ContextVar 调用链、耗时
    metrics.py              # 有界 counter/histogram/gauge、标签基数与失败降级
    health_registry.py      # 本地脱敏健康快照，插件卸载清理
    events.py               # PLUGIN_LOADED/TASK_CANCELLED/DATA_RECOVERED/MCP_EXPOSED 有界框架事件
    plugin_facade.py        # PluginObservability 绑定插件身份的健康、指标与上下文门面
    sanitize.py             # 凭据、患者及插件自定义敏感字段递归脱敏
    instrumentation.py      # 数据库写入测量（原异常照常传播）
    names.py                # 框架指标名称单一来源
  font/                     # 用户和插件字体注册表（与 UIKit 内置 MiSans 分开）
    font_record.py          # FontRecord dataclass（frozen, slots）：字体注册记录
    exceptions.py           # FontInstallError：字体安装失败异常
    manager.py              # FontManager 单例：字体安装/卸载（复制到 data/fonts/）、
                            #   注册表持久化（data/fonts/fonts.json 原子写，惰性恢复）、
                            #   QFontDatabase 应用级注册（进程内生效）、系统字体回退解析
  i18n/                     # 多语言子系统（语言文件：框架 ui/text/<语言代码>.xml，
                            #   插件 <插件目录>/text/<语言代码>.xml，一个语言一个 XML 文件）
    catalog.py / loader.py  # TextCatalog 数据模型 + XML 解析与目录级惰性缓存（CatalogCache）
    fallback.py             # 回退解析：语言代码解析（zh-TW→zh）、取词回退链、ERROR_TEXT 常量
    settings_store.py       # I18nSettingsStore：config/i18n.json + config/plugin_languages.json
                            #   （均 schema v1，原子写，损坏备份 .json.corrupt.bak 重建）；
                            #   DEFAULT_LANGUAGE="zh"（开发者设定，用户不可改）
    plugin_registry.py      # PluginTextRegistry：插件语言包自动注册表（扫 text/*.xml）
    facade.py               # PluginI18nFacade：绑定插件 UUID 的取词门面（ILocalizationFacade 实现，
                            #   经 PluginServices.localization 注入）
    ixplugin_i18n.py        # resolve_i18n_field：IXPlugin.json name/description 多语言字段解析
    language_manager.py     # LanguageManager 单例（QObject）：tr() 取词（当前语言→默认语言→ERROR_TEXT）、
                            #   set_language 实时切换（language_changed 信号）、每插件语言覆盖三级解析；
                            #   __init__.py 按 PEP-562 惰性导出（避免拉起 PySide6）
ui/                         # 界面层
  main_window.py / title_bar.py / usage_panel/
                            # 主菜单只保留「编辑」，包含保存当前工作、当前插件操作、插件管理、GitHub Key 管理、
                            # 从 GitHub 安装插件、全屏、显示技能面板、设置。默认 Ctrl+P 和 Ctrl+L 支持改键
  shortcuts/                # 主窗口动作、焦点、连续键、按挂载目标派发、全屏恢复入口，见 docs/ui/shortcuts.md
  dialog_geometry.py        # 设置及相关子窗口的初始客户区尺寸，按父窗口所在屏幕收缩
  settings/                 # 编辑 → 设置，按需加载界面、Provider、AI 用量查询、启动、快捷键、关于六页
    shortcuts/              # 按键反查、范围筛选、录制、转移和应用。标准操作与 F11/F12 固定
    startup.py              # 启动偏好即时保存，按插件 ID 预览，下次启动通过技能面板打开一次，托盘恢复不重放
    providers/              # 默认按 Ctrl+L 直达，逐实例草稿显式保存，地址或密钥变化丢弃旧请求，详见 docs/ui/settings.md
  window_display.py         # 主窗口 F11 原生全屏与 F12 技能面板显隐，独立切换，不改宽松/紧凑偏好
  uikit_bootstrap.py        # UIKit 导入引导（main.py 首个业务 import：扩展 sys.path 使
                            #   InstructionX_UIKit 以顶层包导入，保证 ThemeManager 单例唯一）
  uikit_i18n.py             # 框架默认语言与插件根作用域，监听器随父对象销毁
  uikit_theme.py            # 全局主题入口：apply_uikit_theme(app, light/dark/auto) +
                            #   requested_theme_mode() 偏好、current_theme_mode() 生效值 + 排除区（标题栏/技能面板/工作区）兼容 QSS 附录
  rhi_surface.py            # 顶层 RHI Surface 匹配（窗口标志确定后、show 前调用，
                            #   Qt 自动选择图形 API；不再强制 OpenGL 或预热 GL）
  native_window_frame.py    # Windows 非分层主窗口宿主 + DWM 圆角/阴影；
                            #   避免直接 Canvas/RHI 缩放后的点击穿透，其他平台保持原路径
  InstructionX_UIKit/       # PySide6 组件库（独立仓库 KKPIP-Tech/InstructionX_UIKit 的同步副本，
                            #   alpha-v1.0.5：tokens/theme 主题系统 + 197 个 QWidget 组件（含 BudgetSliderGroup、
                            #   MarkdownView 与 math_render）+ 13 布局 + 52 动画 + 完整 Iconoir 图标库 +
                            #   原生图表引擎（默认 QCanvasPainterWidget + QRhi 直接绘制，显式
                            #   QQuickView + Scene Graph RHI 快照回退，offscreen/raster 软件参考；
                            #   大数据紧凑存储/降采样/采样金字塔 + set_stream_data）+ 蓝图节点图 +
                            #   code_editor/ 仿 VS Code 代码编辑器（含语言补全与并排/内联 DiffEditor）+
                            #   mermaid/ 子包（官方 mermaid.js WebEngine 渲染 + 自绘降级 +
                            #   交互查看器）、desktop/data/spatial/medical 与 resources/uikit.rcc。仅同步组件包，
                            #   不引入上游 Demo，主项目不修改库内文件）
  skills_panel/             # 插件技能面板（默认紧凑，宽松/紧凑双模式；紧凑为切换行内仅图标插件列表，
                            #   保留主题底色且无黑框（border: none，ScrollArea 为 QFrame.Shape.NoFrame）、
                            #   分组展开区无外轮廓、统一行高、
                            #   开启插件主色背景、隐藏滚动条、
                            #   溢出时 UIKit 左右箭头；在「设置 → 界面设置」中
                            #   切换并通过 skills_panel_mode 持久化；plugin_group_widget.py 分组折叠控件：
                            #   文件夹形式收起、点击行内向右展开、展开区区分背景；
                            #   scroll_navigation.py 负责溢出检测、分页滚动与边界禁用）
  work_area/                # 插件 Widget 宿主区（切换插件时缓存 UI 状态）
  text/                     # 框架语言文件目录（<语言代码>.xml：zh.xml 默认语言必须完整，
                            #   文件内 <group> 分组 + <text key> 条目，占位符仅命名式 {name}）
  tray/                     # 系统托盘子系统：TrayIconManager 门面（四项菜单：显示主窗口/
                            #   正在运行的插件/后台正在运行的任务/退出，两个状态子菜单
                            #   aboutToShow 动态重建）+ TrayBackend 平台后端注册表/工厂
                            #   （win32 后端 + generic 兜底，macOS/Linux 预留扩展点）
  dialog/                   # 各类对话框（GitHub 安装、开源许可等）
    update_dialog.py           # 手动检查更新：完整 Release 时间线（含 Pre-release、按时间倒序）、
                               #   最新/当前版本标识与定位、发布说明、用户确认后按 Tag 启动外部向导
    close_confirm_dialog.py    # 关闭确认对话框：退出程序/最小化到托盘/取消 三按钮，
                               #   每次关闭必问（无记忆选项），Esc/叉号等价于取消
    plugin_management_dialog.py  # 插件管理对话框：安装/升级/降级/卸载 + 分组与排序
                                 #   （替代原 plugin_order_dialog 的菜单入口）；
                                 #   详情面板含「语言…」按钮与语言状态行（无语言包置灰）、
                                 #   「移至官方插件 / 移至第三方插件」按钮（文案随当前 Tab 变化）；
                                 #   「安装本地插件包」按当前 Tab 决定目标目录
    github_key_manager_dialog.py # GitHub Key 列表、验证、默认 Key 与删除（显示绑定插件影响）
    github_key_editor_dialog.py  # Key 添加/编辑与后台身份验证（Token 密码输入）
    github_key_rebind_dialog.py  # 私有插件失效来源 Key 的验证与重新绑定
    github_private_repo_notice.py # 安装页私有仓库、Key 与账号显式提示
    local_package_install_dialog.py  # 本地插件包安装对话框：选 zip → 自动识别
                                 #   单插件/插件集（任意层嵌套）→ 勾选后一次装完；
                                 #   target_scope 决定新插件的目标目录（官方/第三方）
    language_dialog.py        # 可独立调用的界面语言对话框，主窗口通过界面设置中的下拉框切换语言
    plugin_language_dialog.py # 插件语言选择对话框（「跟随框架（默认）」+ 插件实际提供的语言，
                              #   经 set_plugin_language 持久化每插件语言覆盖）
    llm_settings/           # 保留独立的 LLM 设置对话框及其自动保存行为，主窗口通过设置页及默认快捷键 Ctrl+L 进入 settings/providers/
                            #   dialog 主壳 + provider_list_panel/provider_detail_panel/
                            #   model_section/provider_editor_dialog/model_edit_dialog/
                            #   health_check_dialog/snapshot_checks/sync_models_dialog + workers/theme/icons/widgets/
                            #   constants/feedback（自动保存语义；Theme token 实时取自 UIKit 令牌，
                            #   apply_dialog_theme 经 theme_changed 实时跟随应用主题）
utils/
  logging_tools.py          # LoggerManager 单例（滚动文件日志，输出 logs/application.log）、get_name()
  i_logger.py               # ILogger 接口
  image_utils.py            # 图片工具（load_image_as_base64，原 LLMPluginService 方法迁出）
  thread_utils.py           # 工作线程 → UI 线程封送（run_in_ui_thread 等）
  gc_main_thread.py         # 主线程循环 GC 守卫（gc.freeze/disable + QTimer 回收，缓解原生闪退）
  macos_dock_icon.py        # macOS Dock 栏应用图标设置（AppKit，非 macOS 空操作）
plugin/                     # 官方/示例插件（kebab-case 目录；仅用于本地开发验证，非框架捆绑列表，
                            #   不视为框架公共契约的一部分，其余能力按需通过 GitHub 安装器获取）
custom_plugin/              # 第三方插件目录（与框架解耦）
workers/                    # 预留扩展
scripts/                    # 冒烟/截图/演示脚本（见“测试”一节）
test/                       # pytest 测试
docs/                       # 完整中文技术文档（架构、核心模块、API、插件开发）
config/ data/ logs/         # 运行时生成：配置、数据、日志
```

### 核心设计约定

- **单例模式**：`PluginManager`、`DataProvider`、`BackgroundTaskManager`、`LLMProvider`、`LLMConfig`、`LLMPluginService`、`MCPManager`、`FontManager`、`LanguageManager`、`LoggerManager` 均为单例（`XxxManager._instance`，部分提供 `get_xxx()` 访问器；`LLMPluginService` 为模块级 `_instance`）。测试中重置单例要清 `_instance`。
- **接口与实现分离**：共享类型统一定义在 `core/interfaces/`，其他模块从这里 re-export，避免循环导入。
- **关闭行为约定**：`main.py` 已 `setQuitOnLastWindowClosed(False)`，「关窗即退出」的隐式链路被切断，退出时机完全由代码显式控制（`QApplication.quit()`）；主窗口 `closeEvent` 统一拦截全部关闭路径（自绘叉子 / 标题栏右键 / Alt+F4 / 任务栏右键关闭），每次弹出 `CloseConfirmDialog` 询问「退出程序 / 最小化到托盘 / 取消」（无记忆选项）；托盘菜单「退出」与 Windows 注销/关机（`commitDataRequest` 回调置 `_force_quit`）走静默直退，不弹窗、不阻塞系统关机。`application.exec()` 返回后由 `core/application_lifecycle.py` 统一关闭外部调用、任务、MCP、插件、LLM 和存储，最后释放 UI，并输出全局截止期与逐步骤结果。
- 后台任务回调在**工作线程**执行，更新 UI 必须通过 `utils/thread_utils.py` 封送到 UI 线程。
- **原生宿主与 RHI Surface 初始化**：主窗口在窗口标志确定后、首次 `show()` 前依次调用 `ui/native_window_frame.py` 的 `prepare_native_window_frame()` 和 `ui/rhi_surface.py` 的 `prepare_rhi_surface()`。Windows 使用非分层宿主与 DWM 外层圆角/阴影，避免直接 Canvas/RHI 下原生命中区域停留在初始尺寸；不得恢复逐像素透明分层路径。macOS Cocoa 保留透明宿主并交给 Qt 自管理，避免 QRhiWidget 与 WebEngine 离屏帧崩溃。顶层 Surface 必须与 Qt 自动选择的 RHI API 一致，不得强制 OpenGL，也不保留旧 GL 预热。
- **Canvas / RHI 视口**：Chart 与 Blueprint 真实窗口默认 `QCanvasPainterWidget + QRhi`；`UIKIT_CHART_BACKEND` / `UIKIT_BLUEPRINT_BACKEND` 可显式选择 `rhi` 完整快照回退，`raster` 仅供软件参考。Cocoa 多视口持续更新时，Canvas 同步调度保留已经激活的单次零延迟定时器，避免 `update()` 与 `frameSubmitted` 反复 `start(0)` 造成内容同步饥饿；Windows 维持原有调度行为。框架内趋势图使用内置 `heatmap`，全量构建后清除渲染器显示名，让 Tooltip 回退到日期，同时保持直接 Canvas 所需的精确类型。真实验收使用 Win32 客户区抓图，不能用 `QWidget.grab()` 捕获原生 QQuickView 内容。

### 插件开发约定（重要）

框架从 `plugin/`（官方）和 `custom_plugin/`（第三方）的**一级子目录**加载插件（跳过 `_` 前缀目录）。每个插件：

- 必需文件：
  - `entrance.py`：定义 `IPlugin` 子类（插件入口/胶水层），构造函数可接收 `services: PluginServices` 注入
  - `information.py`：定义 `IPluginInfo` 子类（版本用 `PluginVersion.from_string("release.x.y.z")`、`service_api` 工具描述等）；提供 `service_api` + `service.py`（类名以 `Service` 结尾）时，框架**自动注册跨插件 API 并同步为 MCP 工具**（不自动进入 LLM ToolRegistry，LLM 直接调用需插件实现 `IPlugin.llm_tools` 或自行注册）
  - `service.py`：插件服务/公开 API 层
  - `config/`：插件配置目录
  - `text/`：插件语言包目录（**必需**，`<语言代码>.xml` 一个语言一个文件；框架加载时自动扫描注册并经 `PluginServices.localization` 供插件取词；对未提供语言包的存量插件保持兼容、行为不变）
- 硬性规则（见根目录 `AGENTS-for-PLUGIN-DEV.md`，注意该文件是面向插件开发代理的规范）：
  - **`ui/` 中不写业务逻辑**：槽函数不超过 5 行，委托给 `service.py` / `function/`
  - **所有 import 必须放在文件顶部**（PEP 8 顺序：标准库/第三方/本地），禁止函数级 import（包括为规避循环导入）
  - 无魔法数字
- GitHub 安装描述文件：`IXPlugin.json`（每个插件必需，位于插件子目录，文件名大小写敏感）、`IXRepo.json`（插件仓库索引，所有插件仓库必需，含单插件仓库）；KKPIP-Tech 组织下的插件自动归类为官方插件。
- **插件开发必需的兼容声明**：新开发、更新和发布的插件必须在 `IXPlugin.json.compatible_framework_versions` 填写精确 `PluginVersion` 字符串数组，列出作者实际验证过的框架版本。安装/重装/升级/降级时与当前 `APP_VERSION` 比较；为兼容既有插件，框架仍允许读取缺字段的旧描述文件。缺字段、未列入或声明非法均提示兼容性未经验证，用户可明确选择仍然安装，不因此禁用旧插件，安装器公开方法签名不变。
- 详细文档：`docs/core/plugin-system/plugin-development.md`、`docs/plugins/llm-integration-guide.md`。
- 参考示例：`plugin/` 目录下提供的官方/示例插件（仅用于本地开发验证，非框架公共契约的一部分）；其余能力按需通过 GitHub 安装器获取。

## 配置与数据文件（运行时生成，勿手改结构）

| 文件 | 用途 |
|------|------|
| `config/llm_providers.json` | LLM Provider 实例配置（schema v2：顶层 `version: 2`，实例含 preset_id/adapter/order；v1 自动迁移并生成 .bak 备份；API Key 经 `secure_keys.py` 混淆存储） |
| `config/llm_models_cache.json` | 模型列表缓存（键为实例 id） |
| `config/mcp_config.json` | MCP Server/Client 配置 |
| `config/plugin_order.json` | 插件显示顺序（未分组插件之间的顺序） |
| `config/plugin_groups.json` | 用户自定义分组（schema v2：official/thirdparty 各自含 groups 分组数组 + order 面板统一顺序（分组与未分组插件混排）；v1 自动迁移） |
| `config/plugin_registry.json` | 已安装插件注册表（schema v2：版本/来源/安装时间/`source_visibility`/`source_key_id`；v1 自动迁移并保留 `.migrated-v1.bak`；启动时自动回填） |
| `config/github_keys.json` | GitHub PAT 元数据与 Windows DPAPI 密文或 macOS Keychain 引用（schema v1：命名 Key、默认 Key、账号/类型/验证状态/可选过期信息；不得保存 Token 明文） |
| `data/plugin_backup/{插件ID}/{时间戳}_{版本}/` | 插件目录「包外文件」兜底快照（安装/升级/降级/重装前自动生成，每插件保留最近 3 份，仅人工取回、不自动恢复；见 `core/plugin/plugin_backup.py`） |
| `data/assets/plugins/{插件ID}/` | 插件资产文件（`DataProvider.save_asset` 写入，插件存放运行时文件数据的规范位置） |
| `config/i18n.json` | 框架语言设置（schema v1：`default_language` 开发者设定用户不可改 + `current_language` 用户选择；原子写，损坏备份 `.json.corrupt.bak` 重建） |
| `config/plugin_languages.json` | 每插件语言覆盖（schema v1：`overrides` {插件UUID: 语言代码}，无键=跟随框架；卸载插件自动清除） |
| `data/data.db` | 插件数据（SQLite + WAL；另有 `-wal`/`-shm` 伴生文件） |
| `data/tasks.json` | 后台任务状态 |
| `data/llm_usage.db` | LLM 用量记录（SQLite WAL 增量写入；旧 `llm_usage.json` 仅作迁移来源与旧自定义路径兼容） |
| `data/conversations.db` | LLM 会话持久化（SQLite WAL 按轮次增量提交；旧 `conversations.json` 仅作数据库不存在时的迁移来源） |
| `data/fonts/` | 框架安装字体的存储目录（字体文件 + `fonts.json` 注册表，schema v1：顶层 `version` + `fonts` 数组） |
| `{插件目录}/.plugin_info.json` 或 `data/plugin_identity/{插件目录名}.json` | 插件 UUID（优先前者，插件目录不可写时回退后者） |
| `logs/application.log` | 应用日志 |
| `.tui/` | 原生 Setup 运行时目录（已在 `.gitignore` 忽略）：`preferences.toml` 记录四语言偏好（旧 `lang` 自动迁移）；`work/` 为框架包下载/解压暂存；`backups/` 为覆盖前备份；`tools/` 为自动安装的 uv；`launchers/` 为无窗口启动器。Setup 本体只从 `tools/setup/` 随包目录启动 |
| `logs/tui_setup.log` | TUI 安装向导日志（与应用日志同目录，便于用户反馈问题时一并提供） |

### 环境变量

| 变量 | 作用 |
|------|------|
| `INSTRUCTIONX_DATAPROVIDER_BACKEND` | `sqlite`（默认）/ `json`（回退旧 JSON 后端，写 `data/data.json`） |
| `INSTRUCTIONX_MCP_CONFIG` | 覆盖 MCP 配置文件路径 |
| `INSTRUCTIONX_GITHUB_TOKEN` | 兼容 GitHub API Token（可选）：仅供未传 `key_id` 的底层历史调用回退；界面选择「不使用 Key」时绝不使用；推荐使用多 Key 管理器 |
| `INSTRUCTIONX_LOG_DIR` | 覆盖日志输出目录（默认 `logs/`） |
| `INSTRUCTIONX_LOG_LEVEL` | 覆盖日志级别（如 `DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL`） |
| `DEVELOPMENT_MODE` | 开发模式开关（启用额外日志/调试行为；详见 `utils/logging_tools.py`） |

## 代码风格

- 注释、docstring、日志文案一律使用**中文**（与现有代码一致）。
- 类型标注：新代码应带 type hints。
- import 一律放文件顶部，按标准库 → 第三方 → 本地分组（项目多处用 `# =====...=====` 分隔注释标注分组，见 `main.py`）。**禁止函数级 import**；确有不可避免的必要（如可选依赖的延迟加载）时，必须先向开发者说明必要性并获得许可，且在注释中说明原因。
- 单例访问优先使用已有的 `get_xxx()` 访问器。
- 最小化改动：遵循既有模块边界，UI 层不放业务逻辑。

## 安全注意事项

- **不要提交真实 API Key**：LLM Key 存于 `config/llm_providers.json`（混淆存储，非加密），该目录为运行时数据。
- MCP Server 默认仅监听 `127.0.0.1`；非回环 HTTP 无 Bearer token 必须在绑定端口前失败关闭。对外暴露应同时配置 Host 白名单、请求限流与 TLS；token 使用 Windows DPAPI 保存，兼容读取旧 Base64/明文但不得再以其作为安全边界。
- `dependency_manager.py` 会自动 `pip install` 插件声明的依赖——审查第三方插件的依赖声明。
- `data/`、`config/`、`logs/` 含用户数据，改动其读写逻辑时保持向后兼容（SQLite 后端有 schema 迁移机制，改表结构需新增 migration）。
- 日志、指标标签、健康快照和框架事件必须经 `core/observability/sanitize.py` 脱敏；患者和插件自定义敏感字段标记不得写入诊断产物。框架事件仅用于基础设施诊断，业务审计格式与持久化仍由插件负责。
- 许可证边界：项目为 AGPL 开源 + 双重许可——修改/衍生作品与网络服务须开源回馈；`./ui/` 界面的名称、LOGO、版权信息与框架标识性描述不得移除（白标需授权）；闭源 SaaS、嵌入第三方商业产品、批量捆绑销售等场景需商业授权；仅经公开插件接口交互的插件为独立作品。

## 文档地图（docs/）

- 架构：`docs/architecture/overview.md`、`module-dependencies.md`；SLO 与性能证据：`foundation-slo.md`、`foundation-performance.md`；故障/兼容/长稳：`foundation-validation.md`；可选进程隔离与 watchdog：`plugin-isolation.md`；部署灰度与最终证据：`foundation-deployment-guide.md`、`foundation-verification-report.md`
- 主题与 UI 组件：`docs/utils/uikit-theme.md`（UIKit 1.0.5 集成、主题和插件兼容）、`docs/ui/`。1.0.4 历史迁移指南：`docs/ui/uikit-migration-alpha-v104.md`
- 运行时稳定性：`docs/utils/gc-main-thread.md`（主线程 GC 守卫与 paint 闪退排查）
- 插件系统：`docs/core/plugin-system/`（含 `plugin-development.md`）
- 数据层：`docs/core/data-provider/`
- 后台任务：`docs/core/background-task/`
- 字体子系统：`docs/core/font-manager/overview.md`
- 多语言（i18n）：`docs/core/i18n/overview.md`
- LLM：`docs/core/llm-provider/`、`docs/plugins/llm-integration-guide.md`
- MCP：`docs/core/mcp/overview.md`
- 可观测性与框架事件：`docs/core/observability/overview.md`
- 依赖安全：`docs/security/dependency-management.md`
- API 参考：`docs/api/full-reference.md`
- 安装与环境管理：`docs/tui-setup.md`（Rust 原生 Setup：三平台 TUI、四语言、安装/修复/升级、环境包与插件管理、预检回滚、原生资产发布与 dry-run 约定）
- 插件开发快速入门：根目录 `插件开发流程.md`（环境初始化 / 插件仓库配置 / AI 辅助提示词模板，面向插件开发者）

**根目录历史设计报告**（已落地为正式文档，仅作决策溯源参考）：
- `temp/close-to-tray-report-2026-07-31.md` — 关闭确认弹窗与系统托盘运行的实现分析报告（已迁出根目录至 `temp/`）；其内容已被 `docs/ui/system-tray.md` 与 `docs/ui/dialogs.md §8 CloseConfirmDialog` 完整替代，**当前文档地图不再单列**。如需查阅决策溯源可在 git 历史中追踪。
