# 对话框组件

> InstructionX 应用程序中使用的十二个对话框组件的完整说明

---

## 1. AboutDialog 关于对话框

**文件位置**: `ui/dialog/about_dialog.py`

### 1.1 概述

`AboutDialog` 保留独立调用方式。主窗口的「帮助 → 关于」现在进入[设置窗口](main-window.md)的关于页，展示相同的项目与版本信息，可以打开本地框架许可证、组件许可和手动检查更新。

### 1.2 属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog |
| 尺寸 | 最小尺寸 400 x 350，默认尺寸相同（用最小尺寸而非固定尺寸，保证高 DPI/大字体下内容不被裁切） |
| Logo 尺寸 | 128 x 128 |
| Logo 缩放模式 | KeepAspectRatio |

### 1.3 内容

- 项目 Logo（居中显示）
- 项目名称: "InstructionX - CE"（加粗，字号取 UIKit 令牌 `font.title.lg` = 20px）
- 版本号: "版本 Alpha 1.1.4"（次要样式）
- 版权声明: "© 2025-2026 dakuang 版权所有，保留所有权利。"
- 许可摘要与商业授权指引。采用 GNU AGPL v3 或更高版本，附第 7 条附加条款，详见根目录 `LICENSE`。
- 署名「本软件使用了 MiSans 字体。」

### 1.4 使用方式

```python
from ui.dialog.about_dialog import AboutDialog

dialog = AboutDialog(parent_window)
dialog.exec()
```

---

## 2. Provider 设置与独立 LLMSettingsDialog

主窗口通过「编辑 → 设置…」或「AI → LLM 设置...」进入 `ui/settings/providers/`。Ctrl+L 直达同一页。编辑、获取模型和同步结果先进入一个实例的草稿，点击保存后提交。模型参数与健康检查复用下方包内的子窗口。具体操作见[设置使用说明](settings.md)。

以下各节说明 `ui/dialog/llm_settings/` 为独立调用保留的两栏对话框。

### 2.1 概述

`LLMSettingsDialog` 是 LLM Provider 实例的配置管理对话框，采用 **QSplitter 两栏布局**：
- **左栏**（固定 248px）：`ProviderListPanel`，实例列表 + 搜索 + 添加入口
- **右栏**：`QStackedWidget`（空态占位页 / `ProviderDetailPanel` 详情页）

**核心交互语义**：
- **自动保存**：全部编辑（API 密钥、地址、启停开关、模型开关、默认模型等）即时经 `get_llm_config()` 落盘，无「取消/保存」按钮；删除类操作保留中文确认弹窗。
- **预设/实例体系**：每个 Provider 是一个实例，经 `preset_id` 关联目录预设（`core/llm/catalog/`）；「＋ 添加提供商」弹出两页创建对话框（选预设或「自定义 OpenAI 兼容服务」→ 填名称/地址/密钥）。
- **配置变更联动**：`LLMConfig` 变更订阅驱动左栏刷新；`LLMProvider` 惰性刷新保证运行时实例同步。
- **主题跟随**：包内自主主题 token 体系（`theme.py` 的 `Theme` dataclass），token 值不再硬编码，而由 `_theme_from_uikit()` 从 UIKit 设计令牌（`T()`）按全局当前模式（`ui.uikit_theme.current_theme_mode()`）实时构建；`apply_dialog_theme()` 为对话框换肤并连接 UIKit `theme_changed` 信号，实现对话框打开期间实时跟随，作用域仅限对话框自身，不触碰 QApplication 全局样式。
- **统一反馈**：包内 `feedback.py` 提供 `confirm` / `notice` / `info` / `warn` / `success`（基于 UIKit Dialog / Message），替代原 QMessageBox 确认框与轻提示。
- **记住选中**：上次选中的实例经 QSettings（组织 `KKPIP-Tech` / 应用 `InstructionX-CE`）记忆，下次打开时恢复。

### 2.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog |
| 最小尺寸 | 900 x 600 |
| 默认尺寸 | 1050 x 700 |
| 布局 | QSplitter 水平两栏（左栏固定 248px，右栏自适应） |
| 打开方式 | 直接实例化 `LLMSettingsDialog`，主菜单改用统一设置页 |

### 2.3 左侧面板（ProviderListPanel）

- **标题**: "模型服务" 小标题
- **搜索框**: 实时过滤，匹配实例名 / 实例 id / 预设显示名 / 实例下模型 id 与 name（缓存模型 + custom_models）
- **实例列表**: 按配置 `order` 升序渲染，每项为 `ProviderItemWidget`（品牌图标 + 名称 + 自绘启停开关，选中为圆角 pill）；开关切换直接写 `enabled_chat` 落盘
- **添加按钮**: 「＋ 添加提供商」，弹出 `ProviderEditorDialog`（MODE_CREATE 两页流程）
- 重命名 / 删除操作在右栏头部「更多菜单」中（删除保留中文确认弹窗）

### 2.4 右侧面板（ProviderDetailPanel）

按从上到下分为以下区域：

#### 头部区（Header）
品牌图标、实例名称、类型徽章（适配器家族；自定义实例显示「自定义」）、**总开关**（`SwitchButton`，关闭时主体覆盖停用遮罩）、更多菜单（重命名 / 删除提供商）

#### API 配置区
- **API 密钥**：`QLineEdit`（密码模式 + 眼睛图标切换可见性），即时落盘
- **连接检测**：「检测」按钮，经 `ConnectionCheckWorker`（QThread）调用 `LLMProvider.check_provider()`；成功显示「连接正常 · N 个模型」且未启用时自动开启 `enabled_chat`，失败显示错误详情
- **API 地址**：`QLineEdit`（占位符显示目录默认地址）+「重置」按钮（清空实例覆写、回退目录默认）；输入完成即时落盘
- **获取密钥**：`_key_link_btn` 链接，指向 `preset.api_key_url`（目录预设元数据驱动）。注意：`docs_url` 虽在预设中定义，但框架 UI 当前**无消费点**；预设亦无 homepage 字段，UI 不存在「官网」链接

#### 模型区（ModelSection）
- **标题栏**: 计数 / 「↻ 刷新」（`FetchModelsWorker` 后台拉取，内部走 `check_provider()`）/ 「＋ 添加」/ 「检查」（健康检查对话框）/ 「同步」（模型同步对话框）/ 「管理」
- **管理模式**: 工具条（全选 / 删除选中），支持批量操作
- **分组展示**: 模型列表为 `merge_model_entries()`（目录预设 + API 拉取/缓存 + 用户覆写 custom_models）三路合并结果，按主类型（对话/视觉/嵌入/重排序）分组渲染 `ModelRow`（名称、能力徽章、上下文长度、启停开关、删除按钮）
- 模型开关写 `enabled` 覆写、非自定义模型删除写 `hidden` 覆写（均落进 custom_models）；双击模型行打开 `ModelEditDialog` 编辑

#### 默认模型区
- **聊天模型** / **嵌入模型** 两个 `QComboBox`（含「未设置」项），按能力过滤候选模型，选择即时落盘

### 2.5 子对话框

| 对话框 | 文件 | 说明 |
|------|------|------|
| `ProviderEditorDialog` | `provider_editor_dialog.py` | 实例添加/编辑：MODE_CREATE 两页流程（选预设列表或「自定义 OpenAI 兼容服务」→ 填名称/Base URL/API Key，按预设预填）；MODE_EDIT 编辑既有实例；实例 id 由 `generate_instance_id()` 生成（预设首实例直接用 preset_id，否则短码 id） |
| `ModelEditDialog` | `model_edit_dialog.py` | 模型条目编辑：能力标签开关组（遵循 embedding/rerank 互斥规则）、context_length、定价与币种；输出经 `normalize_model_entry()` 规范化的统一 schema |
| `HealthCheckDialog` | `health_check_dialog.py` | 逐模型可用性探测（`HealthCheckWorker` 后台调 `LLMProvider.check_model()`）：每行状态（等待/检查中/正常/失败/跳过）+ 延迟 ms + 进度条 + 顶部汇总计数 |
| `SyncModelsDialog` | `sync_models_dialog.py` | 远端模型对比：新增（绿标，可批量添加）/ 已存在（灰标）/ 已失效（红标，可批量清理）三区分组；无远端模型 API 的预设（如 MiniMax）提示「无需同步」 |

### 2.6 包结构与通用组件

| 文件 | 说明 |
|------|------|
| `dialog.py` | 主壳（两栏协调、选中记忆、模型编辑接入、Worker 回收） |
| `constants.py` | 全部尺寸/超时/QSettings 键等命名常量 |
| `theme.py` | 主题 token（LIGHT/DARK `Theme` dataclass）+ QSS 生成 + `apply_dialog_theme()` |
| `icons.py` | 品牌 SVG 图标渲染/着色（`icons/` 资源目录，缺失时降级为字母方块） |
| `widgets.py` | 通用控件（`SwitchButton` 自绘开关、徽章、`ProviderItemWidget`、`ModelRow`、`_BaseFormDialog` 表单基类、焦点光环） |
| `workers.py` | 后台 Worker 线程（`FetchModelsWorker` / `ConnectionCheckWorker` / `HealthCheckWorker`，规范 parent 归属与自销毁） |

### 2.7 使用方式

```python
from ui.dialog.llm_settings import LLMSettingsDialog

dialog = LLMSettingsDialog(parent_window)
dialog.exec()
# exec() 返回后对话框仅被隐藏，需显式销毁，防止隐藏对话框与信号连接累积
dialog.deleteLater()
```

### 2.8 信号与配置同步

`LLMSettingsDialog` 不对外发射 `config_changed` 信号。独立对话框经 `get_llm_config()` 即时保存并发布变更，新设置页经 `LLMConfig.commit_provider()` 显式提交后发布变更。运行中的 `LLMProvider` 通过版本计数惰性刷新。

---

## 3. PluginManagementDialog 插件管理对话框

**文件位置**: `ui/dialog/plugin_management_dialog.py`

### 3.1 概述

`PluginManagementDialog` 是插件的统一管理对话框，集成插件的安装、升级/降级、卸载与自定义分组/排序管理，通过 **编辑 > 插件管理...**（Ctrl+P）打开。

### 3.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog |
| 最小尺寸 | 860 x 560 |
| 布局 | QTabWidget 两页（「插件管理」/「分组与排序」）+ 底部「关闭」按钮 |

### 3.3 功能特性

- **插件管理页**: 官方/第三方两个插件列表 + 右侧详情面板（名称/版本/来源/语言状态行）；工具栏提供「从 GitHub 安装插件…」（内嵌 `GitHubPluginInstallDialog`）、「安装本地插件包…」（打开 `LocalPackageInstallDialog`，自动识别单插件/插件集，**新插件装进当前 Tab 对应的目录**，见 §11）、「刷新」；详情面板提供「检查更新 / 升级 / 降级…」（列出 GitHub Release 版本供选择，降级二次确认并警告数据不兼容风险）、「卸载…」（确认弹窗，可选「同时删除插件数据」）、「语言…」（打开 `PluginLanguageDialog` 设置每插件语言覆盖，插件无语言包时置灰并显示 tooltip，见 §10）与**「移至官方插件 / 移至第三方插件」**（文案随当前 Tab 变化：在官方 Tab 显示「移至第三方插件」，反之显示「移至官方插件」；确认后调用 `PluginManager.move_plugin_to_scope()` 移动插件目录，UUID 与插件数据随目录保留，完成后自动刷新两个列表，见 [plugin-manager.md](../core/plugin-system/plugin-manager.md)）
- **分组与排序页**: 官方/第三方各一个 `GroupEditorWidget`——左侧「面板顺序」为分组与未分组插件的统一混排列表（新建/重命名/设置图标/删除分组、上移/下移），右侧穿梭框编辑选中分组的组内成员与组内顺序；「保存分组与排序」统一提交两个 scope，「重置」放弃工作副本重新加载
- **框架兼容性确认**: GitHub Release 的确认页附带该 Tag 的 `compatible_framework_versions` 评估结果；缺字段、当前版本未列入或声明非法时明确提示兼容性未经验证，用户可取消或选择「仍然安装」。既有降级数据风险警告保留
- **后台执行**: 下载/安装等耗时操作经 `_Worker`（QThread）后台执行，期间禁用对话框防止并发操作
- **确认与提示**: 统一使用 UIKit Dialog / Message（模块级 `_confirm` / `_notice` / `_prompt_text` / `_prompt_item` 辅助函数），替代 QMessageBox / QInputDialog

### 3.4 信号

```python
plugins_changed = Signal()
```

插件集合或分组/排序发生变化（安装/升级/降级/卸载完成、分组与排序保存）时发射；主窗口连接该信号统一刷新技能面板并清空工作区。

### 3.5 使用方式

```python
from ui.dialog.plugin_management_dialog import PluginManagementDialog

dialog = PluginManagementDialog(plugin_manager, parent_window)
dialog.plugins_changed.connect(self._on_plugins_changed)
dialog.exec()
```

### 3.6 插件启动失败提示

主窗口首次显示后会读取 `PluginManager.get_plugin_load_failures()`。存在失败项
时使用 UIKit `Dialog.info()` 显示「插件加载失败」提示框，逐项列出插件名称、
目录、失败原因、缺失依赖/模块和简要错误信息。

触发场景包括：启动依赖自动安装失败、插件入口无效、入口导入异常和缺少
Python 模块。`docs/`、`assets/`、`.github/` 等不含插件特征文件的普通资源
目录会被静默跳过，不会触发提示。

---

## 4. PluginOrderDialog 插件排序对话框（遗留）

**文件位置**: `ui/dialog/plugin_order_dialog.py`

### 4.1 概述

`PluginOrderDialog` 是插件顺序配置对话框，允许用户通过拖拽调整官方插件和第三方插件的显示顺序。

> **注意**：本对话框为遗留代码，无菜单入口、无实际调用方（仅 `ui/dialog/__init__.py` 仍残留 re-export）；其排序功能已被 `PluginManagementDialog` 的「分组与排序」页取代，本节内容仅供参考。

### 4.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog |
| 最小尺寸 | 700 x 500 |

### 4.3 布局

左右分栏布局：

```
┌──────────────────────────────────────────────────────┐
│  拖动插件项来调整顺序                                    │
├──────────────────────────────────────────────────────┤
│  官方插件                       │  第三方插件            │
│  ┌─────────────────────────┐  │  ┌─────────────────┐  │
│  │ 1 LLM Chat              │  │  │ 1 API Demo     │  │
│  │ 2 文本格式化              │  │  │ 2 单位转换     │  │
│  │ ...                     │  │  │ ...            │  │
│  └─────────────────────────┘  │  └─────────────────┘  │
├──────────────────────────────────────────────────────┤
│              [重置]     [取消]     [保存]                │
└──────────────────────────────────────────────────────┘
```

### 4.4 功能特性

- **拖拽排序**: 使用自定义 `OrderListWidget`（继承自 `QListWidget`）的 `InternalMove` 拖拽模式
- **编号图标**: 每个插件项左侧显示编号图标（格式: 编号 + 插件图标）
- **独立排序**: 官方插件和第三方插件分别独立排序
- **重置功能**: 将排序恢复到默认顺序

### 4.5 使用方式

```python
from ui.dialog.plugin_order_dialog import PluginOrderDialog

dialog = PluginOrderDialog(plugin_manager, parent_window)
if dialog.exec() == QDialog.DialogCode.Accepted:
    # 排序已保存，SkillsPanel 需要刷新
    skills_panel.load_skills_from_manager()
```

---
## 5. GitHubPluginInstallDialog GitHub 插件安装对话框

**文件位置**: `ui/dialog/github_plugin_install_dialog.py`；Key 下拉弹层辅助类：`ui/dialog/github_key_combo_box.py`

### 5.1 概述

`GitHubPluginInstallDialog` 是从 GitHub 仓库安装插件的对话框，支持单插件和多插件仓库的用户选择性安装。

### 5.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog |
| 最小尺寸 | 600 x 450 |
| 布局 | 垂直布局 + 堆叠窗口 |

### 5.3 布局结构

```
┌─────────────────────────────────────────────┐
│  从 GitHub 安装插件                           │
├─────────────────────────────────────────────┤
│  GitHub URL: [________________________] [检查] │
│  GitHub Key: [自动 / 命名 Key ▼] [管理 Key…]  │
│  🔒 私有仓库提示（仅私有来源显示）             │
│                                             │
│  ── 插件信息 ──────────────────────────────  │
│  将安装到: 第三方插件目录 (custom_plugin/)    │
│                                             │
│  单插件模式:                                 │
│  ┌─────────────────────────────────────┐   │
│  │ 名称: My Awesome Plugin               │   │
│  │ 版本: release.1.0.0                   │   │
│  │ 描述: 一个强大的插件...                │   │
│  └─────────────────────────────────────┘   │
│                                             │
│  多插件模式:                                 │
│  ☑ plugin-a  (Plugin A)                    │
│  ☑ plugin-b  (Plugin B)                    │
│  ☐ plugin-c  (Plugin C)  ← 未选中          │
│                                             │
│              [取消]  [安装]                  │
└─────────────────────────────────────────────┘
```

### 5.4 功能特性

- **仓库检查**: 输入 URL 后点击「检查」分析仓库类型
- **单/多插件识别**: 自动识别单插件仓库（IXPlugin.json）或多插件仓库（IXRepo.json）
- **选择性安装**: 多插件时显示复选框列表
- **框架兼容性声明**: 单插件详情与多插件条目显示作者声明的验证版本；安装前只对勾选项评估当前框架，未验证时可取消或明确选择「仍然安装」
- **自动目录判定**: 根据 GitHub 组织自动判定安装目录（KKPIP-Tech → plugin/，其他 → custom_plugin/）
- **后台下载**: 使用 QThread 后台下载，不阻塞 UI
- **多 Key 选择**: 第一项为「不使用 Key」，仅匿名访问；需要私有访问时由用户显式选择命名 Key
- **私有仓库提示**: 显示仓库 URL、Key 名称和 GitHub 账号，并在安装前再次确认
- **重新绑定恢复**: 私有插件绑定 Key 失效时，插件管理详情提供重新绑定入口

### 5.4a GitHub Key 相关对话框

- `GitHubKeyComboBox`：安装页专用 ComboBox。`showPopup()` 后通过 `setUniformItemSizes(True)` 和 `doItemsLayout()` 统一选项高度，修复 UIKit 首次弹层行距小于 QSS 项高导致的相邻选项重叠；不修改 UIKit 库，Windows 与其他 ComboBox 行为不变。

- `GitHubKeyManagerDialog`：列出 Key 名称、GitHub 账号、类型、状态、过期信息、最近验证和默认状态；支持添加、编辑、验证、设默认和删除。
- `GitHubKeyEditorDialog`：Token 默认密码显示，可切换可见；编辑时留空表示保留原 Token；未验证通过的输入不保存。
- `GitHubKeyRebindDialog`：显示当前 Key 不可用原因，选择新 Key 并验证目标仓库；失败或取消不覆盖旧绑定。
- `github_private_repo_notice.py`：安装页复用私有仓库提示组件。

### 5.5 信号

```python
plugin_installed = Signal(list)  # List[InstallResult]
```

安装完成后发射，携带每个插件的安装结果。

### 5.6 使用方式

```python
from ui.dialog.github_plugin_install_dialog import GitHubPluginInstallDialog

dialog = GitHubPluginInstallDialog(parent_window)
dialog.plugin_installed.connect(self._on_plugin_installed)
dialog.exec()

def _on_plugin_installed(self, results):
    # 重新加载技能面板
    self.skills_panel.load_skills_from_manager()
```

---

## 6. LicenseDialog 组件许可对话框

**文件位置**: `ui/dialog/license_dialog.py`

### 6.1 概述

`LicenseDialog` 是组件许可展示对话框，以卡片列表的形式展示内置 UIKit、MiSans、Qt Canvas Painter 等依赖和资源的许可详情。窗口标题与页头均为「组件许可」。

### 6.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog |
| 常规最小尺寸 | 900 × 600 |
| 首选尺寸 | 950 × 650 |
| 小屏 | 初始和最小尺寸均受父窗口所在屏幕的可用客户区限制 |

### 6.3 布局结构

```
┌────────────────────────────────────────────────────────────────────────────┐
│  组件许可                                                                │
├──────────────────────┬─────────────────────────────────────────────────────┤
│  [搜索名称...]        │                                                      │
│  ─────────────────   │  MiniMax-Plus2 (MiniMax-M2.5)                       │
│  依赖项              │  ────────────────────────────                         │
│  ...                 │  [MIT]  v1.0.0 | 依赖                               │
│                      │  © xxxx                                             │
│                      │  https://example.com                                │
│                      │                                                      │
│                      │  ┌──────────────────────────────────────────────┐   │
│                      │  │  license 文件内容（等宽字体，可复制）          │   │
│                      │  └──────────────────────────────────────────────┘   │
│                      ├─────────────────────────────────────────────────────┤
│                      │                    [复制全文] [打开文件夹] [关闭]    │
└──────────────────────┴─────────────────────────────────────────────────────┘
```

- **左栏**宽 320 个逻辑像素。支持按名称过滤，名称旁显示清单中的原始版本，下一行显示许可证徽章。
- **右栏**：详情区，含标题、许可证标签、版本、分类、版权信息、链接，下方为许可文件内容（代码块样式，支持复制）
- **底部栏**提供复制全文、打开 licenses 文件夹与关闭。打开时窗口宽度不足 900 个逻辑像素，按钮栏横跨整窗，给长译文和正文留出空间。

### 6.4 数据来源

许可证数据从 `licenses/manifest.json` 的 `dependencies`（依赖）数组读取。MiSans 与 UIKit 等一并列在该数组内，字体有独立许可。每项包含 `name`、`display_name`、`license_type`、`version`、`url`、`copyright` 等字段。

### 6.5 功能特性

- **搜索过滤**：输入名称实时过滤列表项（基于字符串包含匹配）
- **空状态提示**：无匹配结果时显示"未找到匹配的许可证"
- **跟随主题**。更新列表选中态、详情标题和正文配色，保留当前筛选和正在阅读的条目。
- **许可证颜色标签**：根据许可证类型显示不同颜色的徽章（MIT/GPL/Apache 等）
- **复制全文**：将当前显示的许可证全文复制到剪贴板，按钮文字临时变为"已复制！"
- **打开文件夹**：直接打开 `licenses/` 目录

### 6.6 使用方式

```python
from ui.dialog.license_dialog import LicenseDialog

dialog = LicenseDialog(parent_window)
dialog.exec()
```

---

## 7. FontManagerDialog 字体管理对话框

**文件位置**: `ui/dialog/font_manager_dialog.py`

### 7.1 概述

`FontManagerDialog` 是框架字体的管理入口：左栏展示已安装字体（框架管理，来自 `FontManager` 注册记录）、已注册的内置字体与系统字体，右栏提供实时预览（示例文本可编辑、字号可调），底部提供安装/卸载操作。底层能力由 `core/font` 的 `FontManager` 单例提供（详见 [字体子系统概述](../core/font-manager/overview.md)）。

### 7.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog，模态 |
| 常规最小尺寸 | 860 × 560 |
| 首选尺寸 | 920 × 620 |
| 小屏 | 初始和最小尺寸按父窗口所在屏幕收缩 |
| 窗口标题 | 字体管理 |

### 7.3 布局结构

```
┌────────────────────────────────────────────────────────────────────────────┐
│  字体管理                                                                    │
├──────────────────────┬─────────────────────────────────────────────────────┤
│  [搜索字体...]        │  [示例文本输入框]                                     │
│  ─────────────────   │  字号 [ 24 ] (8-72)                                 │
│  已安装字体（分组标题）│  ┌──────────────────────────────────────────────┐   │
│   · SmileySans       │  │                                              │   │
│  内置字体（只读）    │  │                                              │   │
│   · MiSans VF        │  │                                              │   │
│  系统字体（分组标题）  │  │        预览卡片（示例文本实时渲染）            │   │
│   · Microsoft YaHei  │  │                                              │   │
│   · ...（只读）       │  └──────────────────────────────────────────────┘   │
│                      │  当前字体：X / 字体 X 不可用，已回退到系统字体：Y      │
├──────────────────────┴─────────────────────────────────────────────────────┤
│  [安装字体...] [卸载]                                              [关闭]    │
└────────────────────────────────────────────────────────────────────────────┘
```

- **左栏**（280px）：搜索框 + 字体列表，按「已安装字体」、可用时的「内置字体（只读）」和「系统字体」分组。系统组排除内置组已显示的家族名和别名。内置和系统字体都能预览，不能卸载
- **右栏**包含示例文本编辑、字号、预览卡片与解析结果。预览以纯文本显示，字号范围为 8 至 72 磅，默认 24 磅。长文本或大字号时可滚动查看，切换主题保留字号和字体选择。
- **底部栏**：安装字体... / 卸载 / 关闭（主按钮）

### 7.4 功能特性

- **搜索过滤**：按家族名实时过滤列表项（分组标题恒显示）
- **跟随主题**。刷新预览底色、分隔线和空列表提示，保留当前字体、字号和输入内容。
- **实时预览**：预览经 `FontManager.get_font()` 构造，选中字体不可用时自动回退并提示「字体 X 不可用，已回退到系统字体：Y」
- **安装字体**：`QFileDialog` 多选（过滤器 `字体文件 (*.ttf *.otf *.ttc)`），逐个安装；失败经 `Message.warning` 弹窗并记日志，不阻断其余文件
- **卸载**：仅选中「已安装字体」分组项时可用，经 `feedback.confirm` 确认后执行；卸载只移除选中记录，系统或内置的同名字体仍可使用

### 7.5 使用方式

```python
from ui.dialog import FontManagerDialog

dialog = FontManagerDialog(parent_window)
dialog.exec()
```

「编辑 → 字体管理...」和「编辑 → 设置 → 界面设置 → 管理字体」共用 `InstructionXMainWindow._open_font_manager_dialog()`。

---

## 8. CloseConfirmDialog 关闭确认对话框

**文件位置**: `ui/dialog/close_confirm_dialog.py`

### 8.1 概述

`CloseConfirmDialog` 是主窗口关闭行为的确认对话框：所有关闭路径（自绘叉子 / 标题栏右键「关闭(C)」/ Alt+F4 / 任务栏右键「关闭窗口」）统一经主窗口 `closeEvent` 拦截后弹出，**每次必问**，不提供「记住我的选择」。

说明文案：「您希望退出程序，还是最小化到系统托盘继续运行？托盘运行期间插件与后台任务将继续工作。」

### 8.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog，WindowModal（父窗口为主窗口） |
| 最小宽度 | 420 |
| 按钮 | 退出程序（primary，默认按钮）/ 最小化到托盘 / 取消 |
| 样式 | 按钮 `variant` 由 UIKit 全局 QSS 驱动（`set_property(btn, "variant", ...)`），随全局主题自动切换 |

### 8.3 行为语义

- **退出程序**：真正退出（`closeEvent` accept + 经 `_request_application_quit()` 显式退出）
- **最小化到托盘**：隐藏主窗口、托盘图标驻留、弹通知提示（每次都弹，详见 [系统托盘与关闭行为](system-tray.md)）
- **取消**：Esc、对话框叉号、「取消」按钮统一走 `reject()`，等价于取消关闭，窗口保持原状

### 8.4 使用方式

```python
from ui.dialog.close_confirm_dialog import CloseChoice, CloseConfirmDialog

# 一站式：模态弹出并返回三值枚举
choice = CloseConfirmDialog.ask(parent_window)

# 或分步使用
dialog = CloseConfirmDialog(parent_window)
dialog.exec()
choice = dialog.selected_choice()
```

`CloseChoice` 三值枚举：`EXIT`（退出程序）/ `MINIMIZE_TO_TRAY`（最小化到托盘）/ `CANCEL`（取消）；对话框被 reject（Esc / 叉号 / 取消按钮）时 `selected_choice()` 恒为 `CANCEL`。

---

## 9. LanguageDialog 界面语言对话框

**文件位置**: `ui/dialog/language_dialog.py`

### 9.1 概述

`LanguageDialog` 是框架界面语言的选择对话框：列出 `LanguageManager.available_languages()` 扫描到的全部可用语言（`ui/text/*.xml`），确定后实时切换、无需重启。底层能力由 `core/i18n` 的 `LanguageManager` 单例提供（详见 [多语言（i18n）子系统概述](../core/i18n/overview.md)）。

### 9.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog，WindowModal（父窗口为主窗口） |
| 最小宽度 | 360 |
| 打开方式 | 菜单 **编辑 > 语言**（位于「切换主题」之后） |
| 样式 | 按钮 `variant` 由 UIKit 全局 QSS 驱动，随全局主题自动切换 |

### 9.3 行为语义

- 语言列表每行显示「语言自称 (语言代码)」，自称取自该语言文件 `common/language.self_name` 键；当前语言默认选中；语言代码存入 `UserRole`，确定时据此切换（不解析显示文本）；
- **确定**：选中语言与当前不同时经 `LanguageManager.set_language()` 实时切换——持久化到 `config/i18n.json` 并发射 `language_changed` 信号，主窗口/标题栏/技能面板/工作区/用量面板/托盘经各自的 `_retranslate_ui()` 重取词；
- **取消**：`reject()`，不改动当前语言。

### 9.4 使用方式

```python
from ui.dialog.language_dialog import LanguageDialog

dialog = LanguageDialog(main_window)
dialog.exec()
```

---

## 10. PluginLanguageDialog 插件语言对话框

**文件位置**: `ui/dialog/plugin_language_dialog.py`

### 10.1 概述

`PluginLanguageDialog` 为单个插件设置语言覆盖（每插件语言自定义）。由插件管理对话框详情面板的「语言…」按钮打开（插件无语言包时该按钮置灰）。

### 10.2 窗口属性

| 属性 | 值 |
|------|------|
| 窗口类型 | QDialog，WindowModal（父窗口通常为插件管理对话框） |
| 最小宽度 | 360 |
| 构造参数 | `PluginLanguageDialog(plugin_id, plugin_name, parent)` |

### 10.3 行为语义

- 选项列表第一项固定为「跟随框架（默认）」（`UserRole` 存 None，即清除覆盖），其后仅列出该插件 `text/` 目录实际提供的语言（`LanguageManager.plugin_available_languages()`），显示「语言自称 (语言代码)」；
- 当前生效项默认选中（按 `plugin_language_override()` 判断）；
- **确定**：经 `LanguageManager.set_plugin_language()` 持久化覆盖到 `config/plugin_languages.json` 并发射 `plugin_language_changed` 信号，实时生效；插件 Widget 是否跟随刷新由插件自行 connect 信号实现（框架不替插件重绘）；
- **取消**：`reject()`，不改动现有覆盖。

### 10.4 使用方式

```python
from ui.dialog.plugin_language_dialog import PluginLanguageDialog

dialog = PluginLanguageDialog(plugin_id, plugin_name, parent)
dialog.exec()
```

---

## 11. LocalPackageInstallDialog 本地插件包安装对话框

**文件位置**: `ui/dialog/local_package_install_dialog.py`
**入口**: 插件管理对话框 →「安装本地插件包…」（`PluginManagementDialog._on_install_zip()`）

### 11.1 概述

选择本地 zip（典型来源：GitHub 仓库页的「Download ZIP」）后，**自动识别**包内是
**单个插件**还是**插件集**：单插件直接安装；插件集展示勾选列表，一次装完所选插件。
适配任意层嵌套（`repo-<branch>/`、用户二次打包、`macOS` 的 `__MACOSX` 干扰等），
用户不必再解压、翻目录、逐个打包。

**目标目录**由调用方传入：插件管理对话框把**当前 Tab** 对应的范围作为
`target_scope` 交给本对话框（官方 Tab → `plugin/`，第三方 Tab → `custom_plugin/`），
识别预览中的范围标签与最终落盘目录都据此显示；已安装同 id 插件仍沿用其原目录
（升级/降级不搬家，避免同一插件出现两份安装）。

识别规则矩阵与失败诊断见 [GitHub 插件安装器 §4.7](../core/plugin-system/plugin-installer.md)。

### 11.2 窗口属性

| 属性 | 值 |
|------|-----|
| 类型 | `QDialog`（模态，由插件管理对话框 `exec()`） |
| 最小尺寸 | 620 × 460 |
| 标题 | 经 `tr("dialog_local_package_install", "window.title")` 取词 |

### 11.3 布局结构

```
┌──────────────────────────────────────────────────┐
│  本地插件包安装                                     │
├──────────────────────────────────────────────────┤
│  collection.zip                        [选择压缩包…] │
│  识别结果：插件集（未找到 IXRepo.json，由目录扫描识别） │
│  ┌────────────────────────────────────────────┐  │
│  │ ☑ 演示插件五 (v release.1.0.0)              │  │
│  │    一个演示插件                              │  │
│  │    id: demo-five · 包内路径 demo-five ·       │  │
│  │    新安装 · 第三方目录                        │  │
│  ├────────────────────────────────────────────┤  │
│  │ ☑ 演示插件六 (v release.1.0.0)              │  │
│  └────────────────────────────────────────────┘  │
│  已选 2 / 共 2（0 项不可安装）      [全选][取消全选] │
├──────────────────────────────────────────────────┤
│  [进度]  正在安装…          [安装所选]  [关闭]      │
└──────────────────────────────────────────────────┘
```

页面用 `QStackedWidget` 分三态：提示页（未选择/识别中）、结果页（勾选列表）、
无效包诊断页（扫描统计 + 指引，安装按钮不可用）。

### 11.4 行为要点

| 场景 | 界面表现 |
|------|---------|
| 单插件包 | 一行插件信息（名称/版本/安装关系/目标目录/依赖），默认勾选 |
| 插件集包 | 多行勾选列表 + 全选/取消全选 + 计数行，一次装完所选插件 |
| 有 `IXRepo.json` | 按索引识别与排序；索引项默认勾选，未声明项默认不勾选并标注 |
| 无任何插件 | 诊断页显示已扫描目录数/层数/跳过噪声目录数与「应包含 IXPlugin.json」指引 |
| 部分插件不可安装 | 该行置灰并显示原因（缺字段/版本号非法/ID 重复/索引目录不存在），其余可正常安装 |
| 勾选含**降级** | 安装前弹二次确认：列出将降级的插件与版本变化，并提示「降级可能导致数据不兼容或配置丢失」；取消则中止安装（升级 / 重装不弹） |
| 框架兼容性 | 每行显示作者声明的框架版本及当前匹配状态；缺字段、未列入或声明非法时提示兼容性未经验证，允许取消或「仍然安装」；插件集只检查实际勾选项 |
| 安装中 | 进度条可见、选择与安装按钮禁用；运行中关闭会先请求线程中断并等待结束 |

### 11.5 信号与使用方式

```python
from ui.dialog.local_package_install_dialog import LocalPackageInstallDialog

# target_scope：新插件的目标范围（通常取插件管理页当前 Tab 对应的范围）
dialog = LocalPackageInstallDialog(parent_window, installer=installer,
                                   target_scope="official")
dialog.plugin_installed.connect(lambda results: self._refresh_after_change())
dialog.exec()

# 也可直接驱动识别（便于自动化验证，不弹文件选择框）：
dialog.start_inspect("/path/to/package.zip")
```

**实现约定**: 识别与安装都在后台 `QThread`（`_InspectWorker` / `_InstallWorker`）执行；
界面只消费 `LocalInstallPlan`（不写业务逻辑），完成后发 `plugin_installed` 由调用方刷新。

---

## 12. UpdateDialog 检查更新对话框

**文件位置**: `ui/dialog/update_dialog.py`

### 12.1 概述

用户从「帮助 → 检查更新...」或「编辑 → 设置 → 关于 → 检查更新」手动打开 `UpdateDialog`。构造弹窗时通过 `BackgroundTaskManager` 注册一次性 GitHub Release 检查。框架启动、打开设置或进入关于页均不会自动检查。

### 12.2 Release 时间线

- 读取官方 `KKPIP-Tech/InstructionX` 仓库的全部已发布 Release，包含 Pre-release、排除 Draft；分页失败时不展示不完整结果。
- 按 `published_at` 倒序排列（缺失时使用 `created_at`），最新发布位于第一行，不按版本号排序。
- 每行显示 Release 名称、Tag、发布时间以及「最新发布 / 当前版本 / Pre-release / 无法识别版本号」标识。
- 当前版本按 `APP_VERSION` 匹配并加粗，可点击「定位当前版本」滚动到对应行；当前版本未发布时明确提示，不伪造列表位置。
- 选择任意行可查看纯文本发布说明并打开对应 HTTPS Release 页面。

### 12.3 更新操作

默认选中最新发布行。只有所选 Release 的 Tag 可解析且版本高于当前版本时，「更新到所选版本」才可用；旧版本仅用于浏览，不提供降级。

点击更新后，`FrameworkUpdateLauncher` 再次校验版本和 Git 已跟踪文件修改，成功启动原生 Setup（`instructionx-setup --action upgrade --yes --release-tag <tag>`）后发出 `update_started(tag)`。主窗口随后静默退出，由原生 Setup 下载指定 Tag、覆盖程序文件、同步依赖并自检；应用不自动重启。取消、关闭或启动失败均不会触发更新或退出。

后台回调经 `run_in_ui_thread` 封送到 UI 线程；弹窗关闭后忽略迟到结果。文案位于四个框架语言文件的 `dialog_update` 分组。

---

## 13. 相关文档

- [主窗口](main-window.md)
- [系统托盘与关闭行为](system-tray.md)
- [技能面板](skills-panel.md)
- [字体子系统概述](../core/font-manager/overview.md)
- [多语言（i18n）子系统概述](../core/i18n/overview.md)
- [插件系统概述](../core/plugin-system/overview.md)
- [GitHub 插件安装器](../core/plugin-system/plugin-installer.md)
