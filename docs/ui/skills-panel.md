# 技能面板

> SkillsPanel 的结构和功能

---

## 1. 概述

`SkillsPanel` 是应用程序的技能面板组件，提供类似工具栏的插件快捷访问方式。默认使用将插件 Logo 并入切换行的紧凑模式，也可切换回原有宽松模式；两种模式复用同一批插件页面和按钮，用户保存的选择优先于默认值。

**文件位置**: `ui/skills_panel/panel.py`

按 **F12** 可临时收起整个技能面板，把空间留给当前插件。再次按键或勾选「编辑 → 显示技能面板」即可恢复。该操作只改变面板可见性，保留分组、已选插件以及已保存的显示模式。

「编辑 → 设置 → 界面设置」调整紧凑或宽松模式。「启动设置」中的「启动时显示技能面板」只决定下次启动的可见性，两个偏好互不影响。

「启动时打开的插件」从 `SkillsPanel.plugin_choices()` 读取当前按钮的名称和插件 ID，按面板顺序列出官方、第三方及分组内的插件。下拉框以单行显示名称，重名时补充来源，仍相同时附上 ID。启动时 `activate_plugin()` 按 ID 切换分类、展开相应分组并触发按钮。面板按设置隐藏时仍能打开插件，首次显示后再滚动到选中按钮。刷新插件列表时同步重建按钮索引。

---

## 2. 宽松模式结构

```mermaid
graph TB
    subgraph SkillsPanel [SkillsPanel]
        SW[QStackedWidget<br/>堆叠窗口控件]
        OB["official_btn<br/>官方功能 Pill 按钮"]
        TB["thirdparty_btn<br/>第三方功能 Pill 按钮"]
        SEP["skillsSeparator<br/>分隔符"]
        CL["count_label<br/>计数标签"]
    end

    subgraph Page1 [官方功能 页面]
        SA1[ScrollArea<br/>可滚动区域]
        CT1["QWidget#skillsContainer<br/>水平布局容器"]
        GW1[PluginGroupWidget<br/>分组折叠控件]
        B1[未分组技能按钮 1]
        B2[未分组技能按钮 N]
        SA1 --> CT1
        CT1 --> GW1
        CT1 --> B1
        CT1 --> B2
    end

    subgraph Page2 [第三方功能 页面]
        SA2[ScrollArea<br/>可滚动区域]
        CT2["QWidget#skillsContainer<br/>水平布局容器"]
        GW2[PluginGroupWidget<br/>分组折叠控件]
        C1[未分组技能按钮 1]
        C2[未分组技能按钮 M]
        SA2 --> CT2
        CT2 --> GW2
        CT2 --> C1
        CT2 --> C2
    end

    OB -->|切换显示| Page1
    TB -->|切换显示| Page2
    SW --> Page1
    SW --> Page2
```

> **注意**: 标签切换使用自定义 Pill 按钮（非 `QTabWidget` 的 `QTabBar`），通过 `QStackedWidget.setCurrentIndex()` 控制显示页面。

**标签页结构**:
- **官方功能**: 来自 `plugin/` 目录的官方插件
- **第三方功能**: 来自 `custom_plugin/` 目录的第三方插件

**插件分组**:
- 每个标签页内，分组折叠控件（`PluginGroupWidget`，文件夹形式收起、点击展开组内插件按钮）与未分组插件的技能按钮按统一顺序混排（见 `load_skills_from_manager()`）
- 头部区域包含 Pill 切换按钮、分隔符（`skillsSeparator`）与计数标签（`count_label`），计数按插件数量统计（分组不作为独立项计数），由 `_switch_tab()` 更新

### 2.1 紧凑模式与模式切换

紧凑模式复用上节的官方/第三方页面，但将同一个 `QStackedWidget` 移入 Header：

```text
[官方功能|第三方功能] | [插件 Logo 横向 ScrollArea] [左箭头][右箭头]
```

- 计数标签隐藏，水平滚动条固定为 `ScrollBarAlwaysOff`；滚动内容仍可通过箭头、滚轮和触控板移动。紧凑面板及其 Stack、ScrollArea、内容容器均设置为 `border: none`，ScrollArea 同时使用 `QFrame.Shape.NoFrame`，不显示最外层黑色边框或底部分隔线；面板底色继续使用 `color.bg.subtle`，不改为透明，宽松模式样式不变。
- 普通插件、组内插件、分组文件夹和导航按钮的高度均等于两个 Pill 切换按钮的实际渲染高度；按钮宽度为 32px，导航按钮宽度为 28px。首次显示、语言切换和主题切换后重新同步行高。
- 面板总高度为统一行高加 Header 与 Pill 容器既有垂直边距；WorkArea 自动获得释放的空间。
- 紧凑按钮使用 `ToolButtonIconOnly`，Tooltip 只显示未截断的 `plugin_name`；宽松 Tooltip 保持 `plugin_name\nskill_description`。
- 只有当前页溢出时显示左右箭头。箭头使用 UIKit Iconoir `arrow-left` / `arrow-right`，每次滚动一个 `pageStep()`，到边界禁用对应按钮。
- 分组语义不变，文件夹和组内按钮同样紧凑；紧凑分组展开区不显示外边框，展开/收起后重新同步内容宽度，避免旧滚动范围残留。
- 当前开启插件的紧凑按钮使用 `color.primary` 主色背景，悬停使用 `color.primary.hover`，不再沿用宽松模式的浅色 `color.primary.subtle` 渐变；宽松激活样式不变。
- `set_display_mode()` 在布局迁移前保存两个页面的滚动值，迁移后恢复；当前 Tab、激活插件、分组展开状态和各页滚动位置均保持，不重载插件或重建工作区。
- 通过「编辑 → 设置 → 界面设置 → 技能面板」切换密度。PRIVATE 键 `skills_panel_mode` 保存 `relaxed` / `compact`，重启恢复。无保存配置时默认紧凑，非法值或读取失败回退紧凑，保存失败时记录 WARNING 并在设置页提示，本次切换继续生效。

---

## 3. 核心组件

### 3.1 SkillButton

每个技能按钮代表一个插件，包含：
- **图标**: 通过 `IPlugin.skill_icon` 属性动态加载（从插件的 `information.py` 读取，带文件 mtime 缓存）
- **名称**: `IPlugin.plugin_name` 属性
- **描述**: 通过 `IPlugin.skill_description` 属性动态加载（从 `information.py` 读取，失败时回退为插件名称）
- **提示**: 宽松模式显示名称和描述（`plugin_name\nskill_description`）；紧凑模式仅显示完整 `plugin_name`，不使用截断后的按钮文案

**文本自动处理**:
- 允许插件设计者自行决定换行位置（使用 `\n`）
- 文本不含 `\n`（单行模式）：长度大于 13 个字符时直接截断为前 13 个字符并追加省略号（`...`），不自动换行
- 文本含 `\n`（双行模式）：按换行符分割，最多取前 2 行；每行超过 8 个字符时截断为前 8 个字符并追加省略号（`...`）
- 最多显示 2 行
- 避免按钮因文本过长而破坏布局

### 3.2 SkillsScrollNavigator

`ui/skills_panel/scroll_navigation.py` 是独立的横向导航控件，不拥有插件页面：

- `watch(scroll_area)`：监听滚动范围、滚动值和 viewport Resize，重复调用不重复连接。
- `set_current(scroll_area)`：绑定当前官方或第三方页面；`None` 时隐藏导航。
- `set_active(active)`：仅在紧凑模式允许显示导航。
- `set_row_height(row_height)`：同步导航按钮高度和 UIKit 图标尺寸。
- `refresh()`：根据溢出和滚动位置更新可见性与左右按钮禁用状态。
- `schedule_refresh()` 复用导航控件拥有的单次 `QTimer`。页面销毁时清除失效引用。执行回调时再取当前页，切页不滚动旧页，销毁导航后不再收到排队刷新。

普通/禁用图标分别取 `color.text.secondary` / `color.text.disabled`，并通过 `ThemeManager.theme_changed` 重建；导航 Tooltip 接入框架四语言。

### 3.3 按钮状态

| 状态 | 说明 |
|------|------|
| 正常 | 默认透明背景，无边框，`T("color.text.primary")` 文字颜色 |
| 悬停 | 背景变为 `T("color.primary.subtle")`，无边框 |
| 按下 | 背景变为 `T("color.border")`，无边框 |
| 选中/活跃 | 渐变背景 `qlineargradient`（左侧 4% 为 `T("color.primary")`，其余为 `T("color.primary.subtle")`），无边框，`T("color.primary")` 文字颜色，`font-weight: 500` |

---

## 4. 信号

### skill_clicked

```python
skill_clicked = Signal(object)
```

当用户点击技能按钮时发出。

**参数**:
- `plugin`: 被点击的插件实例 (IPlugin)

---

## 5. 核心方法

### 5.1 设置插件管理器

```python
def set_plugin_manager(self, plugin_manager):
    """
    设置插件管理器

    Args:
        plugin_manager: PluginManager 实例
    """
    self.plugin_manager = plugin_manager
```

### 5.2 显示模式

```python
SKILLS_PANEL_RELAXED = "relaxed"
SKILLS_PANEL_COMPACT = "compact"
SKILLS_PANEL_MODES = frozenset((SKILLS_PANEL_RELAXED, SKILLS_PANEL_COMPACT))

panel.set_display_mode(SKILLS_PANEL_COMPACT)
assert panel.display_mode == SKILLS_PANEL_COMPACT
panel.set_display_mode(SKILLS_PANEL_RELAXED)
```

`set_display_mode(mode)` 对非法值抛出 `ValueError`，重复设置当前模式为空操作。按钮新外观由 `SkillButton.set_compact(compact, row_height)` 和 `PluginGroupWidget.set_compact(compact, row_height)` 实现；`row_height` 由面板统一提供，调用方不应另写固定高度。

### 5.3 加载技能

```python
def load_skills_from_manager(self):
    """从插件管理器加载所有技能（按 get_sorted_plugins 返回的统一顺序混排分组与未分组插件）"""
    if self.plugin_manager is None:
        return

    try:
        # 清空现有按钮
        self._clear_layout(self.official_layout)
        self._clear_layout(self.thirdparty_layout)

        # 保留激活插件的引用，以便在新按钮上恢复高亮
        self._active_button = None

        self._populate_scope(_OFFICIAL_SCOPE, self.official_layout)
        self._populate_scope(_THIRD_PARTY_SCOPE, self.thirdparty_layout)

        # 更新当前标签页的计数
        self._switch_tab(self.stacked_widget.currentIndex())
        self._rendered_names = self._collect_plugin_names()
        QTimer.singleShot(0, self, self._sync_compact_content_width)
        self._schedule_navigation_refresh()

    except Exception as e:
        self._logger.error(get_name(), f'从插件管理器加载技能失败: {e}')
```

`_populate_scope()` 按 `get_sorted_plugins(scope)` 的顺序混排分组和未分组的插件按钮。两个分类渲染完毕后，面板按插件实例记录显示名，包含折叠分组中的插件。

### 5.4 添加技能

```python
def add_skill_button(self, plugin, is_official: bool):
    """
    添加一个技能按钮到相应的标签页

    Args:
        plugin: 插件对象
        is_official: 是否为官方插件
    """
    skill_btn = self._create_skill_button(plugin)
    if skill_btn is None:
        return

    # 添加到相应的布局
    if is_official:
        self.official_layout.addWidget(skill_btn)
    else:
        self.thirdparty_layout.addWidget(skill_btn)
```

按钮的创建逻辑已抽取为 `_create_skill_button(plugin)` 工厂方法，供未分组插件按钮与分组控件（`PluginGroupWidget`）共用，保证按钮外观与激活逻辑一致：

```python
def _create_skill_button(self, plugin):
    """创建并连接一个技能按钮（获取插件信息失败时返回 None）"""
    # 获取插件图标和描述
    try:
        icon = getattr(plugin, 'skill_icon', None)
        if icon is None or (isinstance(icon, QIcon) and icon.isNull()):
            # 使用默认图标
            style = self.style()
            icon = style.standardIcon(QStyle.StandardPixmap.SP_FileIcon)

        name = plugin.plugin_name
        description = getattr(plugin, 'skill_description', name)
    except Exception as e:
        self._logger.error(get_name(), f'获取插件信息失败: {e}')
        return None

    # 在新按钮上恢复当前显示模式和激活状态
    skill_btn = SkillButton(icon, name, description, self)
    if self._display_mode == SKILLS_PANEL_COMPACT:
        skill_btn.set_compact(True, self._compact_row_height())
    if plugin is self._active_plugin:
        skill_btn.set_active(True)
        self._active_button = skill_btn

    skill_btn.clicked.connect(lambda checked=False, btn=skill_btn, p=plugin: self._on_skill_clicked(btn, p))
    return skill_btn
```

> **说明**: `add_skill_button()` 只负责调用工厂并加入布局；`_add_group_widget()` 创建 `PluginGroupWidget` 时，将 `_create_skill_button` 作为 `button_factory` 参数传入（签名为 `callable(plugin) -> Optional[QWidget]`，见 `ui/skills_panel/plugin_group_widget.py`），组内插件按钮由该工厂创建。

### 5.5 刷新技能

框架或插件的语言变化时，主窗口调用 `SkillsPanel.retranslate_ui()` 比对显示名快照。快照相同就复用现有按钮。快照变化时，面板重建两个分类下的按钮和分组，恢复已展开的分组及当前插件的高亮。插件实例和工作区页面保持不变。插件如何提供本地化名称，见[国际化说明](../core/i18n/overview.md)第 7.5.2 节。

需要重新加载插件时才调用 `refresh_skills()`。它会先让插件管理器重载插件，再根据新的插件列表重建面板。

```python
def refresh_skills(self):
    """刷新技能列表"""
    if self.plugin_manager:
        self.plugin_manager.reload_plugins()
        self.load_skills_from_manager()
```

### 5.6 清除高亮

```python
def clear_active_state(self):
    """
    公共方法：清除所有按钮的激活状态
    用于当工作区被清空时，取消所有按钮的高亮
    """
    self._active_plugin = None
    self._clear_all_active_states()

def _clear_all_active_states(self):
    """内部方法：清除所有按钮的激活状态"""
    for layout in [self.official_layout, self.thirdparty_layout]:
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item:
                widget = item.widget()
                if isinstance(widget, SkillButton):
                    widget.set_active(False)

    self._active_button = None
```

---

## 6. 使用示例

### 6.1 在主窗口中使用

```python
from ui.skills_panel.panel import SkillsPanel
from core.plugin.manager import PluginManager

# 创建技能面板（传入容器，而非 central_widget）
self.skills_panel = SkillsPanel(self._container)

# 设置插件管理器
self.plugin_manager = PluginManager()
self.plugin_manager.load_plugins()
self.plugin_manager.apply_custom_order()  # 应用自定义顺序
self.skills_panel.set_plugin_manager(self.plugin_manager)

# 加载技能
self.skills_panel.load_skills_from_manager()

# 设置清除高亮的回调
self.work_area.set_clear_highlight_callback(
    self.skills_panel.clear_active_state
)

# 连接信号
self.skills_panel.skill_clicked.connect(self._on_skill_clicked)
```

### 6.2 处理技能点击

`skill_clicked` 连接到 `InstructionXMainWindow._on_skill_clicked()`。主窗口检查挂载请求是否仍有效，再交付插件 Widget。按钮只负责发出信号和维护选中样式。缓存保留、重试和卸载见[工作区](work-area.md)。

---

## 7. 技能按钮外观

### 7.1 宽松按钮结构

```
┌────────────────────┐
│                    │
│       [图标]       │  <- 28x28（固定）
│                    │
│   插件名称         │  <- 可换行
│                    │
└────────────────────┘
```

### 7.2 紧凑按钮结构

```text
┌────────────────────┐
│     插件 Logo      │  <- 最大 20x20，且不得超出统一行高
└────────────────────┘
```

按钮宽度固定 32px，高度由两个 Pill 切换按钮的实际高度决定；左右导航按钮使用相同行高。按钮文本不删除，而是通过 `ToolButtonIconOnly` 隐藏，因此切回宽松后可直接恢复原有截断文案。

### 7.3 悬停提示

宽松模式鼠标悬停时显示：
```
插件名称
技能描述
```

紧凑模式仅显示未截断的插件全名。

---

## 8. 深色模式支持

SkillsPanel 完全支持深色模式。面板本身不做 UI 迁移，属于全局主题的「排除区」：样式由 `ui/uikit_theme.py` 的兼容附录（`_compat_skills_panel_qss()`）提供，颜色全部实时取 UIKit 设计令牌 `T()`，随主题切换自动适配（详见 [UIKit 主题系统](../utils/uikit-theme.md)）。

### 8.1 颜色令牌

SkillsPanel 使用的 UIKit 令牌：

| UIKit 令牌 | 用途 |
|-----------|------|
| `color.bg.subtle` | 面板 / 头部 / 滚动区 / 技能按钮容器背景 |
| `color.bg.muted` | Pill 按钮容器背景、Pill 按钮悬停背景 |
| `color.border` | 面板底部分隔线、分隔符颜色、技能按钮按下背景 |
| `color.text.primary` | 技能按钮文字 |
| `color.text.secondary` | Pill 按钮未激活文字、计数标签 |
| `color.text.tertiary` | 滚动条手柄悬停 |
| `color.border.strong` | 滚动条手柄（正常态） |
| `color.primary` | 激活/选中强调色（Pill 激活背景、激活按钮渐变左色与文字） |
| `color.on.primary` | 激活 Pill 按钮文字 |
| `color.primary.hover` | 激活 Pill 按钮悬停背景 |
| `color.primary.subtle` | 技能按钮悬停背景、激活按钮渐变主色 |

### 8.2 色彩层次

SkillsPanel 与工作区保持色彩层次区分：SkillsPanel 取 `color.bg.subtle`（弱化背景），WorkArea 所在工作区窗口底色为 `color.bg.base`（基底背景），亮/暗两套令牌由 UIKit 统一提供。

### 8.3 样式定义

SkillsPanel 和 SkillButton 的样式定义在 `ui/uikit_theme.py` 的排除区兼容附录（`_compat_skills_panel_qss()`，结构沿用旧 custom.qss，颜色取 UIKit 令牌）：

```css
/* SkillsPanel 容器 */
SkillsPanel {
    background-color: {T("color.bg.subtle")};
    border-bottom: 1px solid {T("color.border")};
}

/* SkillsPanel 头部区域 */
SkillsPanel QWidget#skillsPanelHeader {
    background-color: {T("color.bg.subtle")};
}

/* Pill 按钮容器 */
SkillsPanel QWidget#skillsPillContainer {
    background-color: {T("color.bg.muted")};
    border-radius: 12px;
}

/* Pill 按钮（官方功能 / 第三方功能 切换） */
SkillsPanel QPushButton#skillsPillButton {
    background-color: transparent;
    color: {T("color.text.secondary")};
    border: none;
    border-radius: 9px;
    padding: 2px 12px;
    min-height: 18px;
    max-height: 18px;
    font-size: 12px;
    font-weight: 500;
}
SkillsPanel QPushButton#skillsPillButton:hover {
    background-color: {T("color.bg.muted")};
}
SkillsPanel QPushButton#skillsPillButton[active="true"] {
    background-color: {T("color.primary")};
    color: {T("color.on.primary")};
}
SkillsPanel QPushButton#skillsPillButton[active="true"]:hover {
    background-color: {T("color.primary.hover")};
}

/* 分隔线与计数标签 */
SkillsPanel QLabel#skillsSeparator {
    color: {T("color.border")};
    font-size: 12px;
    background: transparent;
}
SkillsPanel QLabel#skillsCountLabel {
    color: {T("color.text.secondary")};
    font-size: 11px;
    background: transparent;
}

/* 滚动区域样式 */
SkillsPanel QScrollArea {
    border: none;
    background: {T("color.bg.subtle")};
}

/* 横向滚动条 */
SkillsPanel QScrollBar:horizontal {
    height: 8px;
    background: transparent;
    margin: 0px;
}
SkillsPanel QScrollBar::handle:horizontal {
    background: {T("color.border.strong")};
    border-radius: 4px;
    min-width: 30px;
}
SkillsPanel QScrollBar::handle:horizontal:hover {
    background: {T("color.text.tertiary")};
}
SkillsPanel QScrollBar::add-line:horizontal,
SkillsPanel QScrollBar::sub-line:horizontal {
    width: 0px;
    background: none;
}
SkillsPanel QScrollBar::add-page:horizontal,
SkillsPanel QScrollBar::sub-page:horizontal {
    background: none;
}

/* 技能按钮容器 */
SkillsPanel QWidget#skillsContainer {
    background-color: {T("color.bg.subtle")};
}

/* 非激活状态的技能按钮 */
SkillButton {
    border: none;
    border-radius: 8px;
    padding: 2px;
    background-color: transparent;
    color: {T("color.text.primary")};
    text-align: top;
    font-size: 10px;
}
SkillButton:hover {
    background-color: {T("color.primary.subtle")};
    border: none;
}
SkillButton:pressed {
    background-color: {T("color.border")};
    border: none;
}

/* 激活状态的技能按钮（通过 setProperty("active", "true") 触发） */
SkillButton[active="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {T("color.primary")}, stop:0.04 {T("color.primary")},
        stop:0.04 {T("color.primary.subtle")}, stop:1 {T("color.primary.subtle")});
    border: none;
    border-radius: 8px;
    color: {T("color.primary")};
    text-align: top;
    font-weight: 500;
    font-size: 10px;
    padding: 2px;
}
SkillButton[active="true"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {T("color.primary")}, stop:0.04 {T("color.primary")},
        stop:0.04 {T("color.primary.subtle")}, stop:1 {T("color.primary.subtle")});
    border: none;
    padding: 2px;
}

/* 分组按钮展开态（通过 PluginGroupWidget setProperty("expanded", "true") 触发，见 plugin_group_widget.py） */
SkillButton#skillGroupButton[expanded="true"] {
    background: qlineargradient(x1:1, y1:0, x2:0, y2:0,
        stop:0 {T("color.primary")}, stop:0.04 {T("color.primary")},
        stop:0.04 {T("color.primary.subtle")}, stop:1 {T("color.primary.subtle")});
    border: none;
    border-radius: 8px;
    color: {T("color.primary")};
    text-align: top;
    font-weight: 500;
    font-size: 10px;
    padding: 2px;
}
SkillButton#skillGroupButton[expanded="true"]:hover {
    background: qlineargradient(x1:1, y1:0, x2:0, y2:0,
        stop:0 {T("color.primary")}, stop:0.04 {T("color.primary")},
        stop:0.04 {T("color.primary.subtle")}, stop:1 {T("color.primary.subtle")});
    border: none;
    padding: 2px;
}
```

---

## 9. 相关文档

- [主窗口](main-window.md)
- [工作区](work-area.md)
- [IPlugin 接口](../core/plugin-system/iplugin.md)
