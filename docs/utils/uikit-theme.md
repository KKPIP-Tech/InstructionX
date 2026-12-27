# UIKit 主题系统

> InstructionX_UIKit 组件库与全局主题入口的架构设计和核心概念

---

## 1. 概述

`UIKit 主题系统` 是 InstructionX 项目的 UI 主题模块，基于内置的 **InstructionX_UIKit** PySide6 组件库，为应用提供统一的设计令牌（Design Token）与亮/暗双主题。它取代了已删除的旧 StyleQSS 主题系统（`utils/style_qss/` 整包与 `utils/themes.py`），全局配色已统一为 UIKit 设计，不保留旧色板。

**相关文件**:

| 文件 | 说明 |
|------|------|
| `ui/InstructionX_UIKit/` | PySide6 组件库（独立仓库 KKPIP-Tech/InstructionX_UIKit 的同步副本，版本 alpha-v1.0.5），主项目不修改库内文件 |
| `ui/uikit_bootstrap.py` | sys.path 引导，导入即生效，使 UIKit 以顶层包可导入 |
| `ui/uikit_theme.py` | 主题偏好、生效配色和宿主样式附录 |
| `ui/uikit_i18n.py` | 将框架默认语言和插件覆盖绑定到 UIKit 作用域 |

**核心功能**:

- 浅色/深色/跟随系统三种主题模式（auto 映射至 UIKit system）
- 设计令牌 `T()` 实时取色，主题切换全局生效
- 197 个 QWidget 组件、13 布局、52 动画、原生 Canvas/RHI 图表引擎、蓝图节点图、完整 Iconoir 图标库与仿 VS Code 代码编辑器
- 排除区兼容附录：为不做 UI 迁移的区域保留原选择器结构，颜色取 UIKit 令牌
- 对话框与 QMessageBox 已迁移到 UIKit Dialog / Message 组件（仅遗留的 `ui/dialog/plugin_order_dialog.py` 除外，见 §6.1）

---

## 2. InstructionX_UIKit 组件库

### 2.1 库结构

```
ui/InstructionX_UIKit/
├── __init__.py          # 包入口：re-export ThemeManager/T/build_qss/set_property/apply_shadow、
│                        #   LIGHT/DARK/TokenState/FONT_FAMILY/MONO_FAMILY/Breakpoint/DURATION/EASING、
│                        #   get_icon/ICON_NAMES；__version__ = "alpha-v1.0.5"
├── tokens.py            # 设计令牌：LIGHT / DARK 两套令牌字典 + TokenState 状态机
├── theme.py             # ThemeManager 单例 + T() + build_qss() 全局 QSS + set_property + apply_shadow
├── icons.py / iconoir_icons.py  # Iconoir v7.12.1 全量图标（get_icon / search_icons / ICONOIR_NAMES）
├── components/          # 197 个 QWidget 组件（Button/LineEdit/Dialog/Message/Table/ComboBox/DatePicker/
│                        #   BudgetSliderGroup/MarkdownView 等；math_render.py 为公式渲染中枢，
│                        #   独立 QProcess 执行 matplotlib mathtext，复用 LRU 缓存）
├── layouts/             # 13 个布局（HolyGrail/SidebarLayout/MasterDetail/CardGrid/
│                        #   chat_conversation 流式对话布局等）
├── anim/                # 动画（属性动画 / 自绘动画）
├── charts/              # 原生图表引擎（ChartWidget + set_option，ECharts 风格 option）；
│                        #   默认 QCanvasPainterWidget + QRhi 直接绘制，显式 RHI 完整快照回退，
│                        #   offscreen/raster 软件参考；大数据紧凑存储/降采样/采样金字塔、
│                        #   静态层与系列层缓存、流式实时入口 set_stream_data
├── code_editor/         # 仿 VS Code 代码编辑器（CodeEditor/DiffEditor：语法高亮、小地图、
│                        #   查找替换、诊断/断点/折叠、语言感知补全与悬停 provider）
├── mermaid/             # Mermaid 图表渲染（官方 mermaid.js WebEngine 光栅化 + 自绘降级渲染器 +
│                        #   MermaidView 交互查看器，MarkdownView 内部依赖）
├── desktop/ 与 data/   # 工作区、命令与数据视图
├── spatial/ 与 medical/ # 空间及医疗可视化组件
├── resources/uikit.rcc  # MiSans Global 应用级字体资源
└── blueprint/           # 蓝图（节点画布）
```

### 2.2 导入约定（uikit_bootstrap）

`ui.uikit_bootstrap` 将 `ui/` 追加到模块搜索路径，并检查顶层包的实际来源。工作目录有同名包、先导入了 `ui.InstructionX_UIKit` 或外部安装包遮蔽了本地组件时，入口会报告路径冲突。插件与宿主统一从 `InstructionX_UIKit` 导入，以便共享主题、语言和注册表。

**硬性约定**：`main.py` 的第一行业务 import 必须是 `import ui.uikit_bootstrap`（早于任何 `InstructionX_UIKit` / `ui.uikit_theme` 导入）。

```python
# main.py
import ui.uikit_bootstrap  # noqa: F401  必须为第一行业务 import

from PySide6.QtWidgets import QApplication
from ui.uikit_theme import apply_uikit_theme
```

### 2.3 业务代码导入方式

```python
# 设计令牌与主题
from InstructionX_UIKit import T, build_qss, set_property, apply_shadow
from InstructionX_UIKit.theme import ThemeManager

# 组件
from InstructionX_UIKit.components import Button, LineEdit, Dialog, Message, Table, ComboBox, DatePicker

# 图表
from InstructionX_UIKit.charts import ChartWidget
```

### 2.4 同步组件包

当前版本为 [alpha-v1.0.5](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/alpha-v1.0.5)，提交 `3457853d3e956e1785d801160458093b146e72f6`。上游的 `InstructionX_UIKit/` 对应下游的 `ui/InstructionX_UIKit/`，Git 树均为 `fe8c74701cd819eb5eed38d60a30862567dbf1eb`。

1. 固定上游提交，在项目 `temp/` 中只导出该提交的 `InstructionX_UIKit/`。保留下游入口、应用配置、插件、文档和锁文件。上游应用、Demo、示例数据、工具和测试都不属于同步目录。
2. 对比路径与文件内容，检查新增、覆盖和上游删除的资源。保留字体 RCC、38 个预编译 QSB、QML、Mermaid JS、公式 worker 及源文件。按 `.gitattributes` 处理文本换行与二进制资源，避免误改第三方包。
3. 当前 Python 要求为 `>=3.14`，PySide6 固定为 `6.12.0`。核对 `pyproject.toml`、`requirements.txt`、`uv.lock` 和 [第三方声明](../../licenses/InstructionX_UIKit-THIRD-PARTY.md)。保留 MiSans 使用声明。
4. 更新 `scripts/smoke_uikit_sync.py` 的来源、文件总数和摘要，以及测试分支的版本与契约检查。先在干净进程执行 `python -m scripts.smoke_uikit_sync`。该脚本离线验证 540 个文件、Qt 运行库、图标、着色器、字体和兼容入口。Git 仓库另用 `git rev-parse HEAD:ui/InstructionX_UIKit` 核对目录树。
5. 分别以 `canvas`、`rhi`、`raster` 执行 `python -m scripts.smoke_uikit_canvas --scope all --backend canvas`，核对实际后端与日期提示。完整测试使用 `test` 分支的套件，并在旧插件中核对切页、弹层、重载及退出。

### 2.5 插件兼容与数据格式

插件在框架启动后直接使用顶层包。独立脚本先导入 `ui.uikit_bootstrap`。从 alpha-v1.0.4 升级时，重点核对以下调用和数据。区域图与内置起始节点直接使用上游实现。

| 调用场景 | 当前行为与维护建议 |
|---|---|
| 区域图 | 删除对 `charts.components.DEMO_MAP` 的导入。将多边形放进顶层 `geo.regions`，区域名与系列数据的 `name` 对应。`map` 仅作标识，省略区域数据或只写 `demo`、`china-simple` 时没有可显示的区域。每个多边形至少提供三个有效点。 |
| 蓝图节点 | 每次查询内置 `start` 都会得到本地化的 `NodeSpec` 副本。同一语言下内容可相同，不能用 `is` 判断是否为同一定义。可比较返回规格的 `(owner, type_name)`。画布按所在窗口语言创建节点。插件自行注册的同名节点仍按 `owner` 隔离，查询返回原注册对象。 |
| 插件卸载 | 使用 `registry.clear_owner(owner)` 清理本插件定义。它可以重复调用，保留全局和其他插件的节点。`unregister("start", owner=owner)` 在本插件未注册该类型时会回退删除全局定义，避免对它重复调用。 |
| 蓝图文件 | 旧版无版本号的有效图可以加载。新版写出 `schema_version=2` 和 `groups`。画布格式把这两个字段放在 `graph` 内。**首次保存请另存新文件**，保留原件。旧版重新保存会丢失分组和版本字段，无法无损回退。 |
| 输入校验 | 先在副本上检查引脚 ID 唯一、连线端点有效和视图数值有限。图表 option 的版本可省略或使用整数 `1`，与蓝图版本独立。导航项使用非空唯一键并选择可用项。 |
| 旧扩展 | 月份文案随语言生成，应验证显示结果。依赖 `_MONTH_LABELS` 等私有对象的插件需调整。早于 1.0.4 的 GL 专用接口已移除，详见[旧版迁移指南](../ui/uikit-migration-alpha-v104.md)。 |

例如，原先靠地图名显示示意区域的插件可以保留系列数据，显式提供对应的轮廓。

```python
chart.set_option({
    "geo": {"regions": {"A": [[0, 0], [1, 0], [1, 1], [0, 1]]}},
    "series": [{"type": "map", "data": [{"name": "A", "value": 12}]}],
})
```

框架版本与组件版本独立。需要恢复旧发布物时，先停止应用，留存用户数据和新旧两份蓝图。恢复已验证的旧应用、完整组件目录及对应依赖锁，检查残留的新文件与实际导入路径。只覆盖同名文件会留下新版独有模块。不要覆盖用户字体、配置或插件目录。

---

## 3. 全局主题入口（ui/uikit_theme.py）

### 3.1 偏好与配色

```mermaid
flowchart TD
    App["main.py 或主窗口"] --> Host["apply_uikit_theme"]
    Host -->|auto| System["ThemeManager.mode = system"]
    Host -->|light 或 dark| Fixed["固定配色"]
    Qt["Qt 系统色彩提示"] --> System
    System --> Effective["effective_mode"]
    Fixed --> Effective
    Effective --> Widgets["令牌、字体、调色板和组件样式"]
    Widgets --> Refresh["theme_changed"]
    Refresh --> Extra["恢复宿主样式附录"]
    Refresh --> Windows["更新主窗、对话框和用量面板"]
```

### 3.2 初始化和刷新

首次应用安装 Fusion 并在当前 `QApplication` 注册 MiSans。字体只注册一次，后续换肤复用。宿主的 `_HostStyle` 由应用持有，响应主题信号并补回一次标题栏、技能区和工作区样式。主窗口菜单保存的是用户偏好，按亮暗取资源的控件使用生效值。

语言独立于主题。`install_uikit_language()` 在创建主窗前同步 XML 语言。框架负责中、英、法、俄四语，UIKit 内置文案提供中文和英文。法语与俄语保留对应地区，缺少翻译的内置文案回退英文。插件工作区根控件可以有单独的覆盖，显式设置的局部语言和自定义词表继续优先。详见[语言子系统](../core/i18n/overview.md)。

---

## 4. API 参考

### 4.1 apply_uikit_theme(app, theme="auto")

应用 UIKit 全局主题，是应用**唯一**的全局主题应用入口。

| 参数 | 类型 | 说明 |
|------|------|------|
| `app` | QApplication | Qt 应用实例 |
| `theme` | str | `light`、`dark`、`auto` 或 `system`。`auto` 和 `system` 都跟随 Qt 系统配色提示。 |

请求模式无效时抛出 `ValueError`。切换有效模式后，宿主通过 `theme_changed` 恢复专用样式。

```python
from PySide6.QtWidgets import QApplication
from ui.uikit_theme import apply_uikit_theme

app = QApplication([])

# 自动检测系统主题
apply_uikit_theme(app, "auto")

# 强制浅色 / 深色主题
apply_uikit_theme(app, "light")
apply_uikit_theme(app, "dark")
```

### 4.2 current_theme_mode() 与 requested_theme_mode()

`requested_theme_mode()` 返回 `light`、`dark` 或 `auto`。系统改变配色并不会覆盖用户的 `auto` 偏好。

`current_theme_mode()` 返回当前生效的主题模式（`'light'` | `'dark'`），供需要按模式选择资源的代码使用（如 llm_settings 对话框主题）。

```python
from ui.uikit_theme import current_theme_mode

mode = current_theme_mode()  # 'light' 或 'dark'
```

### 4.3 detect_system_theme()

保留给旧调用方的独立查询函数，自动主题不调用它。检测 Windows 系统主题（读注册表 `AppsUseLightTheme`），返回 `'dark'` 或 `'light'`；非 Windows 或读取失败时回退 `'light'`。

### 4.4 主题切换与持久化

主窗口菜单「编辑 → 切换主题」按 **light → dark → auto** 循环调用 `apply_uikit_theme`，选择持久化在 DataProvider 的 `__app_config__` 插件、键名 `theme`（语义与旧版不变）：

```python
# ui/main_window.py
self._theme_map = {'light': 'dark', 'dark': 'auto', 'auto': 'light'}

def _cycle_theme(self):
    next_theme = self._theme_map.get(self._current_theme, 'auto')
    self._current_theme = next_theme
    apply_uikit_theme(QApplication.instance(), next_theme)
    self._save_theme(next_theme)
```

---

## 5. 设计令牌 T()

### 5.1 用法

`T(key)` 取当前主题令牌值（颜色为 str，数值为 int，阴影为 dict），内部委托令牌状态机 `TokenState`，未知键抛 `KeyError`：

```python
from InstructionX_UIKit import T

color = T("color.primary")      # 主色
gap = T("space.4")              # 间距 16px
font_size = T("font.md")        # 正文字号 13px
```

**常用颜色令牌**：

| 令牌 | 说明 |
|------|------|
| `color.bg.base` / `color.bg.subtle` / `color.bg.muted` / `color.bg.elevated` | 背景层级（基底 / 弱化 / 沉默 / 抬升面） |
| `color.text.primary` / `color.text.secondary` / `color.text.tertiary` / `color.text.disabled` | 文字层级 |
| `color.primary` / `color.primary.hover` / `color.primary.pressed` / `color.primary.subtle` / `color.on.primary` | 主色及交互态 |
| `color.success` / `color.warning` / `color.danger` | 语义色，各有 `.hover` 与 `.subtle` |
| `color.border` / `color.border.strong` | 边框 |
| `color.overlay` | 遮罩 |

**常用数值令牌**：

| 令牌 | 值 | 说明 |
|------|-----|------|
| `font.xs` / `font.sm` / `font.md` / `font.lg` | 11 / 12 / 13 / 14 | 正文字阶 |
| `space.0` / `space.05` / `space.1` ~ `space.6` / `space.8` / `space.10` / `space.12` / `space.16` | 0 / 2 / 4 ~ 24 / 32 / 40 / 48 / 64 | 间距阶梯（键集非连续，无 `space.7` 等） |
| `radius.sm` / `radius.md` / `radius.lg` / `radius.pill` | 4 / 6 / 8 / 999 | 圆角 |
| `shadow.sm` / `shadow.md` / `shadow.lg` | dict | 投影规格（配合 `apply_shadow(widget, level)`） |
| `duration.*` / `easing.*` | int / QEasingCurve | 动画时长与缓动 |

### 5.2 ThemeManager

```python
from InstructionX_UIKit.theme import ThemeManager

manager = ThemeManager.instance()
# 应用主题从 ui.uikit_theme.apply_uikit_theme 进入
manager.set_mode("dark")    # 切换模式，发射 theme_changed(mode)
manager.toggle()            # 亮 / 暗互切
manager.mode                # 请求模式 light / dark / system
manager.effective_mode      # 生效配色 light / dark
manager.tokens              # 当前模式的令牌字典
manager.theme_changed.connect(on_theme_changed)  # 主题切换信号
```

### 5.3 build_qss 与辅助函数

```python
from InstructionX_UIKit import build_qss, set_property, apply_shadow
from InstructionX_UIKit.theme import ThemeManager

# 由令牌字典生成全局 QSS（亮/暗双主题完全由 tokens 参数化）
qss = build_qss(ThemeManager.instance().tokens)

# 设置动态属性并刷新样式（unpolish/polish）；
# name="size" 自动映射为 "uiksize"（规避 QWidget 内置 size 属性冲突）
set_property(widget, "variant", "primary")

# 按令牌为控件添加投影（level 为 "sm"/"md"/"lg"）
apply_shadow(widget, "md")
```

---

## 6. 常用组件速查

```python
from InstructionX_UIKit.components import (
    Button, IconButton,          # 按钮（variant: default/primary/dashed/text/link/danger）
    LineEdit, TextArea, ComboBox, DatePicker, SpinBox, Switch, CheckBox, RadioButton,  # 输入
    Dialog, Drawer, Message, Notification, Popconfirm, Popover,  # 反馈
    Table, Tabs, Tree, Pagination, Descriptions,  # 数据展示
    Card, Empty, Alert, ProgressBar, Skeleton, Spinner,  # 容器与状态
)
from InstructionX_UIKit.charts import ChartWidget

# 按钮：variant + size
btn = Button("确定", variant="primary", size="md")

# 阻塞式对话框（exec 阻塞，替代 QMessageBox）
dialog = Dialog(parent, title="确认删除")
dialog.set_text("删除后不可恢复，是否继续？")
accepted = dialog.exec() == Dialog.DialogCode.Accepted

# 非阻塞轻提示（顶部居中，自动消失）
Message.info(parent, "操作完成")
Message.success(parent, "保存成功")
Message.warning(parent, "请先选择一项")

# 图表（ECharts 风格 option，用量趋势图已从 QtCharts 迁移至此）
chart = ChartWidget(parent)
chart.set_option({"xAxis": {...}, "series": [...]})   # 全量重建（结构变化时）
chart.set_stream_data(values, series=0)               # 增量换数据（结构未变时）
```

### 6.1 QMessageBox → Dialog / Message 替换规则

QMessageBox 在框架中已基本移除（仅遗留的 `ui/dialog/plugin_order_dialog.py` 仍在使用，属待迁移代码），替换规则：

| 旧用法 | 新用法 |
|--------|--------|
| `QMessageBox.question(...)`（确认） | UIKit `Dialog`（`exec()` 阻塞，按返回值判断） |
| `QMessageBox.information/warning/critical(...)`（结果告知） | UIKit `Dialog`（`ok_text="知道了"`, `show_cancel=False`） |
| 轻量提示（校验失败、操作完成等） | `Message.info/success/warning(parent, text)`（非阻塞） |

llm_settings 包内进一步封装为 `feedback.py`：`confirm` / `notice`（阻塞式 Dialog）与 `info` / `warn` / `success`（非阻塞 Message）。

### 6.2 图表引擎接入约定

框架侧接入 `InstructionX_UIKit.charts` 必须遵守以下约定（当前唯一使用方为 `ui/usage_panel/trend_chart.py`）：

| 约定 | 说明 |
|------|------|
| 绘制视口自动选后端 | `ChartWidget` 在构造期创建视口：真实窗口默认 `QCanvasPainterWidget + QRhi`，显式 `UIKIT_CHART_BACKEND=rhi` 使用完整快照，`raster` 仅供软件参考；offscreen/minimal 自动使用软件视口。旧 `UIKIT_CHART_GL` 已删除 |
| RHI Surface 与顶层窗口 | 主窗口在窗口标志确定后、首次显示前调用 `prepare_native_window_frame()` 与 `prepare_rhi_surface()`，避免重型子控件触发可见窗口重建；Windows 使用非分层宿主和 DWM 外层圆角/阴影，防止直接 Canvas/RHI 缩放后点击穿透，macOS 保持原透明路径。不再执行 GL 预热。真实验收使用 Win32 客户区抓图，`QWidget.grab()` 不能覆盖原生 QQuickView 子窗口 |
| 两种数据入口 | `set_option(option)` 全量重建：深拷贝 option、重建渲染器与坐标系、播放旧→新插值动画；`set_stream_data(values, series=N)` 只换数据：不重建、不启动动画，适合同结构高频刷新。结构（系列构成 / 坐标范围 / 系列名）变化时必须走全量入口 |
| 层级缓存与失效 | 1.0.5 的静态层缓存键包含配置版本。全量设置或合并配置会递增版本，流式更新保留版本，轴与刻度稳定时可复用缓存。 |
| 日历类图表 | 切换日期区间时用全量 `set_option`。宿主 `ui/usage_panel/trend_chart.py` 在设置渲染器显示名后仍调用 `invalidate_all_caches()`，同时刷新月份标签与日期提示。仅更新原区间数值时走流式入口。 |
| 公开扩展点 | `register_series(type_name, cls)` 注册系列渲染器；`register_component(name, cls)` 注册 option 组件（协议：`option_key` 类属性 + `layout(rect)` + `paint(p, anim_t)`）。自定义系列受 Canvas 精确类型检查限制，必须验证是否回退 RHI。框架趋势图改用内置 `heatmap` 并在全量构建后清除渲染器显示名，以兼顾直接 Canvas 与日期 Tooltip |

---

## 7. 排除区兼容附录

### 7.1 机制

`ui/uikit_theme.py` 的 `_build_compat_qss()` 为三个**不做 UI 迁移**的区域保留原有选择器结构、尺寸与字号（如 12px），颜色一律实时取 UIKit 令牌 `T()`：

| 排除区 | 主要选择器 |
|--------|-----------|
| CustomTitleBar（`ui/title_bar.py`） | `CustomTitleBar`、`QLabel#titleText`、`QMenuBar#titleMenuBar`、`#btnMinimize` / `#btnMaximize` / `#btnClose`、`QWidget#windowControls` |
| SkillsPanel / SkillButton（`ui/skills_panel/`） | `SkillsPanel`、`#skillsPillContainer`、`#skillsPillButton[active]`、`#skillsSeparator`、`#skillsCountLabel`、`SkillButton[active]`、`SkillButton[compact]`、`#skillGroupButton[expanded]`、`QToolButton#skillsScrollButton` |
| WorkArea 占位 / 错误标签 | `QLabel[placeholder="true"]`、`QLabel[error="true"]` |

附录选择器（objectName / 类名 / 动态属性）比 UIKit 的裸类选择器更具体，且拼接在全局 QSS 之后，同优先级下天然胜出。

> `ThemeManager.apply()` 可能重置应用样式表。请使用 `apply_uikit_theme()`，让宿主统一管理兼容附录。

### 7.2 排除区约定

- `ui/title_bar.py` 与 `ui/skills_panel/plugin_group_widget.py` 仅有取色改动（`T("color.text.primary")` / `T("color.bg.muted")` / `T("color.primary")`），其余代码与结构未动，QSS 样式全部由兼容附录提供；
- 新开发的功能区域**不得**加入排除区，应直接使用 UIKit 组件与令牌；排除区仅服务于上述三个历史区域，随其后续 UI 迁移逐步移除。

---

## 8. llm_settings 对话框主题机制

`ui/dialog/llm_settings/` 包有自主的 token 化 `Theme` dataclass（`theme.py`），但 token 值**不再硬编码**（原 LIGHT/DARK 硬编码色板已删除），而是由 `_theme_from_uikit()` 从 UIKit 令牌 `T()` 实时构建：

- `build_qss(theme)` 从 token 生成对话框作用域 QSS；
- `apply_dialog_theme(dialog)` 为对话框完成 palette + stylesheet + 自绘控件换色的一次性应用，并连接 UIKit `theme_changed` 信号，实现对话框打开期间**实时跟随**全局主题切换；
- 作用域约定：主题只应用于传入的对话框自身（setPalette / setStyleSheet），**绝不触碰 QApplication 全局 palette / stylesheet**；
- 包内新增 `feedback.py`：`confirm` / `notice` / `info` / `warn` / `success`，基于 UIKit Dialog / Message 统一用户反馈（见 6.1）。

---

## 9. 使用示例

### 9.1 应用启动（main.py）

```python
import sys
import ui.uikit_bootstrap  # noqa: F401  必须为第一行业务 import

from PySide6.QtWidgets import QApplication
from ui.uikit_theme import apply_uikit_theme

app = QApplication(sys.argv)
apply_uikit_theme(app)   # theme 缺省为 "auto"，自动检测系统主题
```

### 9.2 业务代码取色

```python
from InstructionX_UIKit import T

label.setStyleSheet(f"color: {T('color.text.secondary')}; font-size: 12px;")
```

### 9.3 动态切换主题

```python
from ui.uikit_theme import apply_uikit_theme
from PySide6.QtWidgets import QApplication

def switch_to_dark(app: QApplication):
    apply_uikit_theme(app, 'dark')

def switch_to_light(app: QApplication):
    apply_uikit_theme(app, 'light')
```

---

## 10. 注意事项

1. **导入顺序**：`main.py` 第一行业务 import 必须是 `ui.uikit_bootstrap`，否则库内绝对导入会 ImportError
2. **唯一入口**：全局主题只允许通过 `apply_uikit_theme()` 应用，不要直接调用 `ThemeManager.apply()`（会丢失兼容附录）
3. **不修改库内文件**：`ui/InstructionX_UIKit/` 是独立仓库的同步副本，主项目不做任何修改
4. **Fusion 样式**：`ThemeManager.apply()` 会将应用样式设置为 `Fusion`，这是全局 QSS 的基础
5. **size 属性别名**：Qt 中 `setProperty("size", ...)` 无效，组件尺寸请通过 `set_property(widget, "size", v)` 设置（内部自动映射为 `uiksize`）
6. **运行依赖**由 `pyproject.toml` 声明并与 `requirements.txt` 同步。`PySide6==6.12.0`、`matplotlib>=3.11.1`、`qrcode[pil]>=7.4` 和 `numpy>=2.0` 是组件包依赖，图表引擎在导入时需要 NumPy。
7. **排除区只减不增**：兼容附录仅覆盖标题栏 / 技能面板 / 占位标签三个历史区域，新区域一律使用 UIKit 组件

---

## 11. 相关文档

- [主窗口文档](../ui/main-window.md)
- [技能面板文档](../ui/skills-panel.md)
- [工作区文档](../ui/work-area.md)
- [对话框组件](../ui/dialogs.md)
- [系统架构概述](../architecture/overview.md)
