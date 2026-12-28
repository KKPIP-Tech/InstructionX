# 主窗口

> InstructionXMainWindow 的结构和功能

---

## 1. 概述

`InstructionXMainWindow` 是应用程序的主窗口类，负责整体界面的布局和组件协调。

**文件位置**: `ui/main_window.py`

**基类**: `QMainWindow` (PySide6)

### 只展示插件页面

先打开插件，再按 **F11** 和 **F12**。插件工作区会覆盖当前屏幕，窗口标题、菜单和技能面板都被隐藏。两个按键可以交换顺序，各再按一次即可恢复。插件自己的工具栏、页签和内边距由插件控制。

| 快捷键 | 编辑菜单 | 按下后的效果 |
|---|---|---|
| F11 | 全屏 | 进入系统全屏，隐藏标题栏和菜单，移除窗口边距。再按一次恢复原来的普通窗口或最大化状态。 |
| F12 | 显示技能面板 | 收起或恢复技能面板，当前插件保持打开。 |

两个开关只作用于当前主窗口，不保存到下次启动。按住按键不会连续切换。主窗口进入全屏后仍能使用这两个快捷键。如果打开了对话框，先将焦点切回主窗口。

**启动默认值**可在「编辑 → 设置 → 启动设置」独立选择。修改后立即保存，示意图显示下一次启动的布局。普通窗口与全屏都可以显示或隐藏技能面板。启动时没有打开插件且面板隐藏，可以点击空态中的「显示技能面板」链接或按 F12 恢复。

`main.py` 只在启动时调用一次 `show_at_startup()`，先同步面板勾选状态，再调用 `show()` 或 `showFullScreen()`。托盘恢复不重读启动设置。两个布尔值由 `core/display_preferences.py` 经 DataProvider 写入 `__app_config__` 的 PRIVATE 命名空间，关闭通知。缺失、非布尔值或读取异常分别回退至 `startup_fullscreen=False` 与 `startup_skills_panel_visible=True`。写入失败提示用户并还原开关。

---

## 2. 窗口结构

```mermaid
graph TB
    subgraph Window [InstructionXMainWindow]
        Container[QWidget#mainContainer - 容器 - 圆角/透明]
        CL[_container_layout - 垂直布局 margins-8,0,8,8]
        TitleBar[CustomTitleBar - 固定40px - Logo+标题+菜单栏+窗口控制]
        Content[content_layout - 中间层VBox spacing-5]
        SP[SkillsPanel - 宽松125-135px / 紧凑按统一行高]
        WA[WorkArea - 工作区]
    end

    Container --> CL
    CL --> TitleBar
    CL --> Content
    Content --> SP
    Content --> WA
```

> **注意**：菜单栏（编辑、AI、帮助）实际嵌入在 `CustomTitleBar` 内部（通过 `set_menu_bar()` 放置在标题和窗口控制按钮之间）。macOS 主窗口保留 `WA_TranslucentBackground`；Windows 在创建原生句柄前关闭该属性，改由 DWM 提供外层圆角与阴影，避免直接 Canvas/RHI 下缩放后的点击穿透。

---

## 3. 核心组件

### 3.1 菜单栏

菜单栏包含三个菜单：**编辑**、**AI**、**帮助**。**所有菜单与菜单项的文案统一由 `_retranslate_ui()` 经 `LanguageManager.tr()` 取词设置**——初始化末尾（`__init__`）首次填充，`LanguageManager.language_changed` 信号触发整体重设。

```python
def _create_menus(self) -> None:
    # 获取原生菜单栏并移到自定义标题栏
    menu_bar = self.menuBar()
    menu_bar.setNativeMenuBar(False)
    self._title_bar.set_menu_bar(menu_bar)

    # 编辑菜单（文案由 _retranslate_ui 设置，此处只建结构）
    self._menu_edit = menu_bar.addMenu("")
    self._action_plugin_manage = QAction(self)
    self._action_plugin_manage.setShortcut("Ctrl+P")
    self._action_plugin_manage.triggered.connect(self._open_plugin_management_dialog)
    self._menu_edit.addAction(self._action_plugin_manage)

    self._action_font_manage = QAction(self)
    self._action_font_manage.triggered.connect(self._open_font_manager_dialog)
    self._menu_edit.addAction(self._action_font_manage)

    self._menu_theme_action = QAction(self)
    self._menu_theme_action.triggered.connect(self._cycle_theme)
    self._menu_edit.addAction(self._menu_theme_action)

    # 插件区模式（位于主题切换正下方，选择持久化，不显示勾选状态）
    self._action_skills_mode = QAction(self)
    self._action_skills_mode.triggered.connect(self._toggle_skills_panel_mode)
    self._menu_edit.addAction(self._action_skills_mode)

    # 界面语言（打开 LanguageDialog 实时切换）
    self._action_language = QAction(self)
    self._action_language.triggered.connect(self._open_language_dialog)
    self._menu_edit.addAction(self._action_language)

    self._action_github_keys = QAction(self)
    self._action_github_keys.triggered.connect(self._open_github_key_manager)
    self._menu_edit.addAction(self._action_github_keys)

    self._menu_edit.addSeparator()

    self._action_github_install = QAction(self)
    self._action_github_install.triggered.connect(self._open_github_plugin_install_dialog)
    self._menu_edit.addAction(self._action_github_install)
    self._display_actions.add_to_menu(self._menu_edit)
    self._menu_edit.addSeparator()
    self._action_settings = QAction(self)
    self._action_settings.triggered.connect(self._open_settings)
    self._menu_edit.addAction(self._action_settings)

    # AI 菜单 - 由 _create_ai_menu 创建
    self._create_ai_menu(menu_bar)

    # 帮助菜单
    self._menu_help = menu_bar.addMenu("")
    self._action_check_update = QAction(self)
    self._action_check_update.triggered.connect(self._open_update_dialog)
    self._menu_help.addAction(self._action_check_update)
    self._action_about = QAction(self)
    self._action_about.triggered.connect(self._open_about_dialog)
    self._menu_help.addAction(self._action_about)
    self._action_license = QAction(self)
    self._action_license.triggered.connect(self._open_license_dialog)
    self._menu_help.addAction(self._action_license)

    # 首次填充全部菜单文案（语言切换时由 language_changed 触发重设）
    self._retranslate_ui()
```

**AI 菜单** (`_create_ai_menu`) 包含以下菜单项：

**编辑菜单中的 GitHub Key 管理**：打开 `GitHubKeyManagerDialog`，支持多 PAT 命名、验证、默认 Key、删除和失效状态查看。安装对话框与插件管理工具栏也提供同一入口。

```python
def _create_ai_menu(self, menu_bar):
    self._ai_menu = menu_bar.addMenu("")

    # LLM 设置 (Ctrl+L)
    self._action_llm_settings = QAction(self)
    self._action_llm_settings.setShortcut("Ctrl+L")
    self._action_llm_settings.triggered.connect(self._open_llm_settings_dialog)
    self._ai_menu.addAction(self._action_llm_settings)

    # 用量查询
    self._action_usage = QAction(self)
    self._action_usage.triggered.connect(self._open_usage_panel)
    self._ai_menu.addAction(self._action_usage)
```

`language_changed` 信号接线（位于 `_setup_tray()` 之后）：

```python
get_language_manager().language_changed.connect(self._retranslate_ui)
```

点击 **LLM 设置...** 调用 `_open_llm_settings_dialog()`，打开 `LLMSettingsDialog`（`ui/dialog/llm_settings/` 包，两栏布局、自动保存语义）进行 LLM Provider 实例配置。

点击 **用量查询** 调用 `_open_usage_panel()`，在模态对话框中嵌入 `UsagePanel` 查看 token 用量和费用统计。

### 3.2 自定义标题栏 (CustomTitleBar)

**文件位置**: `ui/title_bar.py`

主窗口采用无边框（FramelessWindow）设计，通过 `CustomTitleBar` 实现窗口控制功能：

- **Logo 显示**: 从 `ui/logo.png` 加载 24x24 应用 Logo
- **标题文字**: 从 `QApplication.applicationName()` 获取，默认显示 "InstructionX"
- **菜单栏集成**: 内嵌 QMenuBar，与样式系统无缝结合
- **固定高度**: 40px（`setFixedHeight(40)`）
- **窗口控制按钮**: 三个按钮（最小化、最大化/还原、关闭），均为 `IconButton`（图标由 QPainter 自绘），每个按钮 45x40；最小化按钮最小化到任务栏，关闭按钮（及 Alt+F4 等全部关闭路径）经主窗口 `closeEvent` 拦截后弹出关闭确认对话框（详见 [系统托盘与关闭行为](system-tray.md)）
- **拖拽移动**: 按住标题栏拖动可移动窗口；从最大化状态拖动时自动先还原到正常窗口再移动
- **双击操作**: 双击标题栏切换最大化/还原状态

### 3.3 主题切换

主窗口支持浅色/深色/跟随系统三种主题模式，通过 **编辑 > 切换主题** 菜单切换。

`main.py` 在构造窗口和插件前设置应用主题并调用 `install_uikit_language()`。菜单和存储使用 `requested_theme_mode()`，跟随系统时保持 `auto`。自绘控件通过 `current_theme_mode()` 获取实际亮暗值。Qt 外观变化时由 UIKit 更新样式，宿主恢复附录。

**主题循环**: 浅色 → 深色 → 跟随系统 → 浅色

```python
# 主题映射
self._theme_map = {'light': 'dark', 'dark': 'auto', 'auto': 'light'}
```

**主题持久化**: 用户选择的主题自动保存到 DataProvider 的 `__app_config__` 插件中，键名为 `theme`。下次启动时自动应用保存的主题。

**实现方法**:
- `_load_saved_theme()`: 启动时从 DataProvider 加载保存的主题
- `_cycle_theme()`: 循环切换主题（light → dark → auto），调用 `apply_uikit_theme()` 并保存
- `_save_theme(theme)`: 保存主题到 DataProvider
- `_update_theme_action_text()`: 更新菜单项文字，显示当前主题
- `_update_container_style()`: 重新应用容器圆角样式（切换主题或窗口状态时调用）

**主题应用**（UIKit 全局主题，详见 [UIKit 主题系统](../utils/uikit-theme.md)）:
```python
from ui.uikit_theme import apply_uikit_theme

# 设置主题
apply_uikit_theme(QApplication.instance(), theme)
```

**菜单显示**:
```
切换主题 (浅色)      # 当前是浅色
切换主题 (深色)      # 当前是深色
切换主题 (跟随系统)   # 当前是跟随系统
```

### 3.4 技能面板 (SkillsPanel)

按 **F12** 或切换「编辑 → 显示技能面板」，可隐藏或恢复整个面板。隐藏后插件工作区接管面板和间距占用的高度。再次显示时沿用原来的宽松或紧凑模式，保留当前插件及其输入内容。未设置启动偏好时默认显示面板。

- **位置**: 窗口顶部（标题栏下方）。
- **宽松模式**: 高度最小 125px、最大 135px；头部显示 Pill 切换按钮和插件计数，第二行显示图标上文下文的插件按钮及按需可见的滚动条。
- **紧凑模式**: Pill 切换按钮右侧直接嵌入仅图标的插件滚动行，不显示计数器、滚动指示条、面板或分组展开区外轮廓（保留 `color.bg.subtle` 底色，边框为 `border: none` 且 ScrollArea 为 `QFrame.Shape.NoFrame`）；普通插件、分组及导航按钮均与 Pill 切换按钮实际等高，开启插件使用主色背景，面板高度另含既有容器边距。
- **溢出导航**: 仅当前页溢出时显示左右箭头，使用 UIKit Iconoir，按可视页滚动并在边界禁用。
- **页面**: `QStackedWidget` + 自定义 Pill 按钮，包含官方（`plugin/`）和第三方（`custom_plugin/`）两个标签页；每个标签页内部为 `QScrollArea` + 横向 `QHBoxLayout`。
- **模式入口**: 「编辑 → 切换主题」正下方；新安装或无保存配置时默认紧凑。PRIVATE 键 `skills_panel_mode` 保存 `relaxed` / `compact`，重启恢复，非法值或读取失败回退紧凑。
- **通信**: 通过 `skill_clicked` 信号与主窗口通信；模式切换保留当前 Tab、激活插件、分组展开状态和各页滚动位置。

```mermaid
graph TB
    subgraph SkillsPanel [SkillsPanel]
        SW[QStackedWidget]
        OB[官方功能 Pill 按钮]
        TB[第三方功能 Pill 按钮]
    end
    OB -->|切换| SW
    TB -->|切换| SW
    SW --> SA1[QScrollArea]
    SW --> SA2[QScrollArea]
    SA1 --> C1[container - HBoxLayout]
    SA2 --> C2[container - HBoxLayout]
    C1 --> B1[SkillButton × N]
    C2 --> B2[SkillButton × M]
```

> **注意**: 标签切换使用自定义 Pill 按钮 + `QStackedWidget` 实现，而非 `QTabWidget`。

### 3.5 工作区 (WorkArea)

- **位置**: 窗口中部（技能面板下方）
- **特性**: 可伸缩，占用剩余空间
- **功能**: 显示当前选中插件的 Widget
- **初始状态**: 显示占位文本 "点击上方技能按钮，在此处显示插件功能"（`ui/work_area/work_area.py` 第 35 行的占位 QLabel，文案经 `tr("work_area", "placeholder")` 取词）

### 3.6 用量查询面板 (UsagePanel)

- **文件位置**: `ui/usage_panel/` 包（`panel.py` 组装与数据编排，`kpi_card.py` KPI 卡片，`trend_chart.py` 趋势面板，`history_table.py` 历史面板，`formatting.py` 格式化工具）
- **打开方式**: 通过 **AI > 用量查询** 菜单，在模态对话框中展示
- **布局**: 整体内容置于 `QScrollArea` 垂直滚动区内；KPI 卡片为固定高度（92px）；趋势面板高度按热力图内容自适应（单元格边长 = 可用宽度 / 周数，上限 28px，范围切换与窗口宽度变化时同步调整）；历史面板高度随当前页行数自适应（行高 27px，保证整页记录完整显示）；窗口缩小时页面整体上下滚动，各区块高度不变
- **功能**: 提供 Token 用量统计、趋势图表和明细查询
- **渲染后端**: 趋势图控件在构造期创建绘制视口，真实窗口默认使用 `QCanvasPainterWidget + QRhi` 直接绘制；显式 `UIKIT_CHART_BACKEND=rhi` 可回退到完整快照，offscreen/raster 使用软件参考。主窗口在首次显示前已匹配 RHI Surface，面板在对话框 `exec()` 之前构造，不经过旧 GL 预热
- **组件**:
  - 顶部标题行（主标题 + 副标题）
  - KPI 卡片区（总请求数、输入 Token、输出 Token、总 Token、缓存命中率、平均耗时，含「较上周期 ±x.x%」同比）
  - 用量趋势面板（UIKit ChartWidget 日历热力图，GitHub 贡献图风格：行=星期、列=周序；近半年 / 近一年 / 自定义范围；请求数 / 输入 Token / 输出 Token 指标切换；悬停提示显示「日期: 当日值」；无 visualMap 指示条与图例；色带为 UIKit 令牌 primary.subtle→primary，随主题换肤。面板使用内置 `heatmap` 系列以进入直接 Canvas，并在全量构建后清除渲染器显示名，让 Tooltip 回退为日期；渲染按「结构是否变化」分流——指标或区间变化走 `set_option` 全量重建，仅数值刷新走 `set_stream_data` 增量通路（不重建 option / 坐标系 / 渲染器），增量写入失败自动回退全量重建；宿主全量重建并调整提示信息后调用 `invalidate_all_caches()`，详见 `docs/utils/uikit-theme.md` §6.2）
  - 使用历史面板（Provider / Model / 对话ID 筛选 + 明细表格 + 分页）
  - 明细表格（10 列：时间、Provider、Model、输入、输出、总Token、缓存命中、缓存Token、耗时、流式；按时间倒序，最新记录在第 1 页）
  - 分页控件（每页 50 条）

---

## 4. 初始化流程

```mermaid
flowchart TD
    A[__init__] --> B[super.init]
    B --> C[设置窗口属性 - FramelessWindow + TranslucentBackground]
    C --> D[设置窗口尺寸]
    D --> E[获取主题偏好 requested_theme_mode]
    E --> F[加载主题和技能面板偏好 _load_interface_preferences]
    F --> G[创建中心容器 _container]
    G --> H[创建 CustomTitleBar]
    H --> I[_create_menus 创建菜单]
    I --> J[_create_main_layout]

    J --> K[初始化 PluginManager]
    K --> L[load_plugins 加载插件]
    L --> M[apply_custom_order 应用顺序]

    M --> N[_create_main_layout 中创建 SkillsPanel]
    M --> O[_create_main_layout 中创建 WorkArea]
    N --> P[设置回调]
    O --> P
    P --> Q[连接 skill_clicked 信号]
    Q --> NW[配置原生窗口边框 prepare_native_window_frame]
    NW --> PW[匹配顶层 RHI Surface prepare_rhi_surface]
    PW --> R[应用容器样式 _update_container_style]
    R --> R2[阴影位图惰性缓存置位 _shadow_pixmap=None]
    R2 --> R3[setMouseTracking 开启鼠标追踪]
    R3 --> R4[托盘状态变量 + _setup_tray 接线]
    R4 --> S[连接框架与插件语言变更信号]
```

主窗口先设置窗口标志、原生边框和 RHI Surface。接着通过 `_load_interface_preferences()` 加载已保存的主题与技能面板模式。其余初始化按以下顺序执行。

| 方法 | 职责 |
|------|------|
| `_build_window_content()` | 创建中央容器、标题栏、菜单和主布局，应用容器样式并监听 UIKit 换肤。 |
| `_setup_window_interaction()` | 准备阴影位图、边缘拖动、鼠标追踪和托盘状态，设置退出防重入标志。 |
| `_connect_language_signals()` | 连接主窗口翻译和插件按钮名称刷新信号。 |

```python
def _create_main_layout(self) -> None:
    # 创建中间内容布局（隔离 skills_panel 和 work_area）
    content_layout = QVBoxLayout()
    content_layout.setContentsMargins(0, 0, 0, 0)
    content_layout.setSpacing(5)
    self._container_layout.addLayout(content_layout)

    # 初始化插件管理器
    self.plugin_manager = PluginManager()
    self.plugin_manager.load_plugins()
    self.plugin_manager.apply_custom_order()

    # 创建技能面板并恢复保存的模式；高度由 SkillsPanel 按模式管理
    self.skills_panel = SkillsPanel(self._container)
    self.skills_panel.set_display_mode(self._skills_panel_mode)
    self.skills_panel.set_plugin_manager(self.plugin_manager)
    self.skills_panel.load_skills_from_manager()
    content_layout.addWidget(self.skills_panel)

    # 创建工作区（可伸缩）
    self.work_area = WorkArea(self._container)
    content_layout.addWidget(self.work_area.get_widget(), stretch=1)

    # 设置回调
    self.work_area.set_clear_highlight_callback(
        self.skills_panel.clear_active_state
    )

    # 连接信号
    self.skills_panel.skill_clicked.connect(self._on_skill_clicked)
```

> **RHI Surface 初始化**（`prepare_rhi_surface`）：主窗口在窗口标志确定后、首次 `show()` 前，根据 `QQuickWindow.graphicsApi()` 的自动选择结果设置顶层 `QSurface` 类型，避免首个 Canvas/RHI 子控件加入时销毁并重建可见窗口。offscreen/minimal 平台为空操作；macOS Cocoa 顶层交给 Qt 自管理，避免 QRhiWidget 与 WebEngine 离屏帧崩溃；旧 `_prewarm_blueprint_viewport`、`QOpenGLWidget` 和 GL 探测已删除。
>
> **Windows 原生宿主**（`prepare_native_window_frame`）：在 `prepare_rhi_surface()` 前关闭顶层 `WA_TranslucentBackground`，并通过 DWM 设置外层阴影与 Windows 11 圆角。直接 Canvas/RHI 与逐像素分层窗口组合曾使原生命中区域停留在初始尺寸，造成放大或最大化后的点击穿透；不得重新改回该分层路径。
>
> **图形 API 选择**：`main.py` 不再调用 `QQuickWindow.setGraphicsApi()` 强制 OpenGL。Chart 与 Blueprint 默认直接 Canvas，显式 RHI 使用完整快照；真实桌面验收通过 Win32 客户区抓图覆盖原生 QQuickView，避免 `QWidget.grab()` 只得到父窗口空白区域。

---

## 5. 信号处理

### 5.1 技能按钮点击

```mermaid
sequenceDiagram
    participant User
    participant SP as SkillsPanel
    participant MW as MainWindow
    participant WA as WorkArea
    participant Plugin

    User->>SP: 点击技能按钮
    SP-->>MW: skill_clicked 信号
    MW->>WA: plan_mount 后调用 clear_keep_highlight
    MW->>Plugin: get_widget 获取 Widget
    Plugin-->>MW: 返回 Widget
    MW->>WA: 检查请求，调用 remember_root 和 add_widget
```

主窗口在隐藏旧页和获取控件前后核对请求序号。最新点击成功挂载后才更新 `_active_plugin`。构造异常或返回无效对象时记录脱敏日志并显示 `PluginLoadError`，切页后旧提示不能再发起重试。缓存、语言覆盖与回收规则见[工作区](work-area.md)。

### 5.2 窗口边缘缩放

主窗口支持 8 个方向的边缘拖拽缩放（无边框窗口的标准交互）：

- **边缘检测**: 窗口边缘 8 像素范围内检测鼠标位置，判断缩放方向
- **支持的方向**:
  - 上、下、左、右（4个边）
  - 左上、左下、右上、右下（4个角）
- **拖拽缩放**: 按住鼠标左键拖拽边缘或角落时，实时计算并应用新的窗口几何尺寸
- **最小尺寸限制**: 缩放时限制最小窗口尺寸（800x600），防止界面异常
- **光标提示**: 鼠标悬停在边缘时自动变换光标形状，提示可缩放方向
- 最大化或全屏时禁用边缘缩放，并取消进入该状态之前的边缘拖动。

```mermaid
flowchart TD
    Mouse[鼠标移动] --> Maximized{窗口已最大化或全屏?}
    Maximized -->|是| Exit[退出边缘检测]
    Maximized -->|否| Detect{"在8px边缘范围内?"}
    Detect -->|是| Direction[判断缩放方向 - 8个方向之一]
    Detect -->|否| Exit
    Direction --> Cursor[设置对应光标]
    Cursor --> Pressed{鼠标按下?}
    Pressed -->|左键按下| Resize[计算新尺寸]
    Pressed -->|否| Wait[等待用户操作]
    Resize --> MinSize{达到最小尺寸?}
    MinSize -->|是| Clamp[限制为800x600]
    MinSize -->|否| Apply[应用新尺寸]
    Clamp --> Apply
    Apply --> Released{"鼠标释放?"}
    Released -->|否| Resize
    Released -->|是| Exit
```

**实现方法**:
- `_get_resize_direction(event)`: 检测鼠标位置对应的缩放方向
- `_get_resize_cursor(direction)`: 根据缩放方向获取对应的光标样式
- `_do_resize(event)`: 执行窗口 resize，应用新尺寸
- `mouseMoveEvent(event)`: 处理鼠标移动事件 - 边缘检测和 resize
- `mousePressEvent(event)`: 处理鼠标按下事件 - 开始 resize
- `mouseReleaseEvent(event)`: 处理鼠标释放事件 - 结束 resize

**光标映射**:
```python
cursor_map = {
    'top': Qt.CursorShape.SizeVerCursor,        # 上下箭头
    'bottom': Qt.CursorShape.SizeVerCursor,
    'left': Qt.CursorShape.SizeHorCursor,      # 左右箭头
    'right': Qt.CursorShape.SizeHorCursor,
    'top-left': Qt.CursorShape.SizeFDiagCursor,    # 左上-右下对角线
    'bottom-right': Qt.CursorShape.SizeFDiagCursor,
    'top-right': Qt.CursorShape.SizeBDiagCursor,   # 右上-左下对角线
    'bottom-left': Qt.CursorShape.SizeBDiagCursor,
}
```

### 5.3 对话框

#### 设置窗口

「编辑 → 设置…」打开 `ui/settings/SettingsDialog`，默认进入界面设置。每个主窗口只持有一个活动实例，分类首次访问时才创建页面，返回时保留页面状态。窗口较窄时分类从侧栏移到顶部选择器。关闭后释放设置窗口及其页面，已挂载插件和工作区不变。

界面设置通过 `_set_theme()` 和 `_set_skills_panel_mode()` 立即应用并保存主题与技能面板密度。「跟随系统」写入 `auto`，实际明暗随系统变化。语言列表来自 `LanguageManager`，切换框架语言不改变插件的独立语言偏好。管理字体沿用原有窗口，内置 MiSans 只读。

#### 检查更新对话框

从 **帮助 > 检查更新...** 或 **设置 > 关于 > 检查更新** 手动打开，完整列出 GitHub Release（含 Pre-release），按发布时间倒序排列并标记当前版本。只有用户选择更高版本并点击「更新到所选版本」后，才启动原生 Setup。主窗口收到 `update_started` 后通过 `QTimer.singleShot(0, ...)` 延迟静默退出，不自动重启。详见 [对话框组件](dialogs.md)。

#### 关于页

**帮助 > 关于** 直达设置的关于页，显示应用标识、名称、`core/version.py` 提供的版本、版权、MiSans 署名和许可摘要。点击「框架许可证」可在本地阅读根目录 `LICENSE`。

#### 组件许可对话框

通过 **帮助 > 组件许可** 或设置的关于页打开，展示 UIKit、MiSans 等内置资源和第三方依赖的许可证详情。

```python
# 文件顶部导入：from ui.dialog.license_dialog import LicenseDialog

def _open_license_dialog(self):
    """打开组件许可对话框"""
    dialog = LicenseDialog(self._settings_dialog or self)
    dialog.exec()
    dialog.deleteLater()
```

#### 字体管理对话框

通过 **编辑 > 字体管理...** 打开，提供字体安装/卸载、已安装、内置与系统字体浏览、实时预览与回退提示（底层为 `core/font` 的 `FontManager`，详见 [对话框组件](dialogs.md)）。

```python
# 文件顶部导入：from ui.dialog.font_manager_dialog import FontManagerDialog

def _open_font_manager_dialog(self):
    """打开字体管理对话框（安装/卸载/预览）"""
    dialog = FontManagerDialog(self._settings_dialog or self)
    dialog.exec()
    dialog.deleteLater()
```

#### LLM 设置对话框

通过 **AI > LLM 设置...** (Ctrl+L) 打开，提供两栏式配置界面。左侧为 Provider 实例列表（搜索联动模型、启停开关、「＋ 添加提供商」），右侧为选中实例的配置详情（API 密钥、API 地址（占位符显示目录默认、可重置）、连接检测、模型列表管理、默认模型选择）。编辑即时落盘（自动保存语义，无「取消/保存」按钮），主题跟随应用主题。详细说明见 [对话框组件](dialogs.md)。

```python
# 文件顶部导入：from ui.dialog.llm_settings import LLMSettingsDialog
#             from core.llm.llm_provider import get_llm_provider

def _open_llm_settings_dialog(self):
    """打开 LLM 设置对话框（自动保存语义；reload_config 为幂等保底调用）"""
    dialog = LLMSettingsDialog(self)

    if dialog.exec() == QDialog.DialogCode.Accepted:
        # 幂等保底：确保 LLM Provider 配置为最新
        get_llm_provider().reload_config()
    # 对话框以主窗口为父对象，exec 返回后不会自动销毁；
    # 显式 deleteLater 释放其 C++ 对象树（含配置订阅面板），
    # 避免多次打开累积隐藏对话框与悬挂回调
    dialog.deleteLater()
```

#### 用量查询面板

通过 **AI > 用量查询** 打开，在一个模态对话框中展示 `UsagePanel`。

```python
# 文件顶部导入：from ui.usage_panel import UsagePanel

def _open_usage_panel(self):
    """打开用量查询面板对话框"""
    dialog = QDialog(self)
    dialog.setWindowTitle("用量查询")
    dialog.setMinimumSize(900, 600)
    # 尺寸对齐用量面板 Demo 的设计密度（1100×760）
    dialog.resize(1100, 760)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(0, 0, 0, 0)
    usage_panel = UsagePanel(dialog)
    layout.addWidget(usage_panel)
    dialog.exec()
```

### 5.4 插件管理

通过 **编辑 > 插件管理...** (Ctrl+P) 打开 `PluginManagementDialog`（安装/升级/降级/卸载 + 分组与排序，详见 [对话框组件](dialogs.md)）。

```python
def _open_plugin_management_dialog(self):
    """打开插件管理对话框（安装/升级/降级/卸载/分组/排序）"""
    dialog = PluginManagementDialog(self.plugin_manager, self)
    dialog.plugins_changed.connect(self._on_plugins_changed)
    dialog.exec()

def _on_plugins_changed(self):
    """插件集合或分组排序变化后的统一刷新"""
    self._active_plugin = None
    self.work_area.clear(retain=self.plugin_manager.get_all_plugins())
    self.skills_panel.load_skills_from_manager()
```

> **注意**：`PluginOrderDialog`（`ui/dialog/plugin_order_dialog.py`）为遗留代码，无菜单入口、无实际调用方（仅 `ui/dialog/__init__.py` 仍残留 re-export）；其排序功能已被 `PluginManagementDialog` 的「分组与排序」页取代。

### 5.5 GitHub 插件安装

```python
def _open_github_plugin_install_dialog(self):
    """打开从 GitHub 安装插件对话框"""
    dialog = GitHubPluginInstallDialog(self)
    dialog.plugin_installed.connect(self._on_github_plugin_installed)
    dialog.exec()

def _on_github_plugin_installed(self, results):
    """GitHub 插件安装完成后的回调：重新加载插件并刷新技能面板"""
    # 重新扫描插件目录加载新插件（此前只刷新面板导致新插件不可见）
    self.plugin_manager.reload_plugins()
    self._on_plugins_changed()
    # 注意：安装结果提示由 GitHubPluginInstallDialog 统一弹出，
    # 此处不再重复弹窗（避免安装成功时出现双弹窗）。
```

### 5.6 窗口状态变化与容器样式

主窗口通过 `changeEvent` 监听 `WindowStateChange` 事件，同步更新：

- **最大化/还原按钮图标**: 最大化按钮为 `IconButton`（`ui/title_bar.py`），图标由 QPainter 自绘而非文字符号；`set_maximized()` 内部调用 `set_icon_type("restore" / "maximize")` 切换图标
- **容器圆角与阴影**: 最大化/全屏时移除圆角（`border-radius: 0px`）且不绘制阴影，还原时恢复 8px 圆角并恢复阴影；圆角由 `_update_container_style()` 处理，阴影的启停由 `paintEvent` 按窗口状态控制
- **阴影实现（重要）**: Windows 外层阴影与系统圆角由 `ui/native_window_frame.py` 通过 DWM 提供；容器内仍保留**预渲染位图 + 9 宫格拉伸绘制**（`_render_shadow_pixmap()` 首次 `paintEvent` 时生成一次，`_draw_shadow_tiles()` 常数时间绘制），macOS 继续使用原透明宿主。**不使用 `QGraphicsDropShadowEffect`**，避免硬件加速视口的帧更新无法触发效果源缓存失效
- **主题自适应**: 使用 UIKit 设计令牌 `T()` 获取当前主题颜色动态设置背景色和边框色

`ui/window_display.py` 中的 `WindowDisplayActions` 把菜单动作同时注册到主窗口，使隐藏菜单后仍能接收快捷键。`menuBar()` 默认返回标题栏内的菜单，避免访问时额外创建占用高度的空菜单栏。

进入全屏使用 `showFullScreen()`。主窗口根据 Qt 的实际状态变化同步勾选、标题栏和布局边距。每次进入全屏只记录一次原有边距和最大化状态，重复的窗口状态通知不会覆盖恢复值。退出全屏时保留 F12 的选择。

---

## 6. 布局属性

| 属性 | 值 |
|------|------|
| 窗口类型 | 全平台 FramelessWindowHint；Windows 使用非分层宿主 + DWM 外层装饰，macOS 保留 WA_TranslucentBackground |
| 最小尺寸 | 800 x 600 |
| 默认尺寸 | 1024 x 768 |
| 容器边距 | 左右 8px，顶部 0px，底部 8px。全屏时四边均为 0 |
| 标题栏高度 | 40px，全屏时隐藏 |
| 容器圆角 | 普通窗口为 8px，最大化或全屏时为 0 |
| 内容布局间距 | 技能面板与工作区之间为 5px，面板隐藏时为 0 |
| 技能面板高度 | 宽松最小 125px、最大 135px；紧凑为切换按钮行高 + Header/Pill 垂直边距 |
| 边缘检测范围 | 8px（用于拖拽缩放） |

---

## 7. 应用关闭生命周期

主窗口发出退出请求。`main.py` 在 Qt `aboutToQuit` 时开始清理，若事件循环直接返回，`finally` 会调用同一个幂等入口。主窗口通过 `prepare_shutdown()` 禁止新操作和二次确认。此时才收集已启动的服务，避免为关闭而创建新单例。

`ApplicationLifecycle` 顺序停止外部调用和新任务、请求插件任务停止、关闭 MCP、卸载插件、关闭任务管理器与 LLM、冲刷用量、关闭 DataProvider，最后关闭窗口并处理 `DeferredDelete`。插件卸载和界面清理在 GUI 线程执行。

`ShutdownReport` 逐步记录成功、跳过、失败或超时，并包含耗时与脱敏错误。单步失败后仍尝试后续步骤。全局截止期限制等待时间，无法强行中断插件回调或不协作的线程。

---

## 8. 相关文档

- [技能面板](skills-panel.md)
- [工作区](work-area.md)
- [对话框组件](dialogs.md)
- [系统架构概述](../architecture/overview.md)
