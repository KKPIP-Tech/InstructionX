# 工作区

> WorkArea 的结构和功能

---

## 1. 概述

`WorkArea` 是主窗口拥有的 `QObject`，负责插件页面的挂载、切换和回收。页面容器由 `get_widget()` 返回。

相关实现见 `ui/work_area/work_area.py`、`ui/work_area/load_error.py` 与 `ui/main_window.py` 的 `_on_skill_clicked()`。

---

## 2. 工作区结构

```mermaid
graph TB
    subgraph WorkArea [WorkArea]
        Root[根 Widget<br/>QWidget]
        VL[QVBoxLayout<br/>垂直布局]
        Placeholder[占位符标签<br/>点击上方技能按钮，在此处显示插件功能]
    end

    Root --> VL
    VL --> Placeholder
```

> **注意**：WorkArea 使用 `QVBoxLayout` 而非 `QStackedLayout`。它维护一个占位符标签，当用户切换插件时，占位符被替换为插件的 Widget；切换回来时 Widget 被隐藏而非销毁，以保留 UI 状态。

启动时技能面板隐藏的情况下，初始占位符显示「显示技能面板」链接。有可用键时附上当前按键（通常为 F12）。点击后复用窗口菜单动作恢复面板，已挂载的插件界面上不显示链接。若[启动设置](settings.md#启动设置)选定的插件 ID 不在当前技能面板中，占位符会同时提示默认插件不可用，保留恢复入口。若找到插件但界面创建失败，工作区提供与手动打开相同的重试链接。

---

## 3. 页面所有权

### 快捷键的活动目标

`clear_keep_highlight()` 递增工作区版本并发出 `unmounting`，在隐藏旧页面前撤销当前命令目标。`_on_skill_clicked()` 等待 `add_widget()` 和同步显示事件返回，仅对本轮成功的请求发出 `mounted(plugin, root, revision)`。`WorkspaceMount` 核对注册表中的实例代次、布局成员和父窗口，并弱引用根控件。隐藏、销毁或移交独立窗口都会让旧操作失效。

技能按钮获得焦点后仍能保存已挂载的文档。缓存、高亮、加载错误页和托盘标记都不能充当保存目标。保存时直接使用现有根，插件自行选择内部文档。参见[保存与连续键](shortcuts.md)。

### 根控件的保留与清理

工作区使用弱引用记录交付的根控件和对应的插件实例标识，容器的 Qt 父子关系管理对象生命周期。插件交给其他窗口的控件不再由工作区销毁。

| 场景 | 处理 |
|------|------|
| 从 A 切到 B 再回到 A | `clear_keep_highlight()` 从布局取走旧页并隐藏，允许插件复用状态。保留按钮高亮。 |
| 基础接口每次创建新页 | `core.interfaces.IPlugin.get_widget()` 直接调用 `_create_widget()`。新页成功交付后，`remember_root()` 才淘汰该实例的旧页。 |
| 使用原插件基类或自定义缓存 | `core.plugin.plugin_interface.IPlugin` 和重写 `get_widget()` 的插件继续管理自己的缓存。工作区仅跟踪实际交付的根。 |
| 调整分组或顺序 | 主窗口用 `clear(retain=plugin_manager.get_all_plugins())` 保留当前插件实例的隐藏页面。 |
| 卸载或热重载 | 实例变更后，清除旧实例仍归本容器的根，包括不在布局中的隐藏页面。普通 `clear()` 默认还会调用已注册的高亮清除回调。 |

## 4. 切换与重入

1. 主窗口先调用 `plan_mount()` 记录预期序号和容器已有的直属页面，再执行 `clear_keep_highlight()`。隐藏旧页可能同步触发插件的 `hideEvent`，进而再次切页。
2. 清空后、获取插件页面后和绑定局部语言后，分别调用 `is_current()` 确认该请求仍然有效。迟到的返回值交给 `discard_stale()`，避免覆盖新页面。
3. 有效页面经 `remember_root()` 和 `add_widget()` 显示。主窗口只在请求仍有效时更新当前插件，托盘菜单据此标记激活项。
4. 插件没有声明 ID 时继承应用语言。提供 ID 时在根控件上绑定该插件的语言覆盖，保留插件自有的局部翻译。详见[多语言子系统](../core/i18n/overview.md)。

## 5. 失败与重试

- 插件返回 `None`、无效 Qt 对象、工作区本身或其父级，或构造时抛出异常，主窗口记录脱敏日志。当前请求调用 `discard_failed()` 清理本次新建且尚未交付的直属页面，保留旧缓存和独立弹窗。
- `PluginLoadError` 是支持重试的 `QLabel`。插件名称经 HTML 转义，只处理 `retry` 链接。切页时立即释放重试回调并调用 `deleteLater()`，避免用户操作已卸载的实例。
- 退出时主窗口拒绝新的挂载请求。工作区和错误提示的语言监听随各自的 Qt 对象销毁。

## 6. 嵌入主窗口

```python
self.work_area = WorkArea(self._container)
self.work_area.set_clear_highlight_callback(self.skills_panel.clear_active_state)
self.skills_panel.skill_clicked.connect(self._on_skill_clicked)
```

## 7. 布局属性

| 属性 | 值 |
|------|------|
| 布局类型 | QVBoxLayout |
| 伸缩因子 | 1（由调用方 `addWidget(..., stretch=1)` 设置，占用剩余空间） |
| 尺寸策略 | 未显式设置（QWidget 默认 Preferred），依靠伸缩因子拉伸 |
| 布局边距 | 0 (无内边距) |

---

## 8. 工作流程

```mermaid
flowchart TD
    A[点击技能] --> B[记录快照并隐藏旧页面]
    B --> C{请求仍有效}
    C -->|否| D[保留新请求的结果]
    C -->|是| E[调用插件 get_widget]
    E --> F{返回结果}
    F -->|请求已过期| G[处理迟到控件] --> D
    F -->|当前请求失败| H[回收未交付页面并显示重试]
    H -->|重试| A
    F -->|当前请求成功| I[记录根控件并绑定语言]
    I --> J[再次检查请求后显示页面]
```

## 9. 相关文档

- [主窗口](main-window.md)
- [技能面板](skills-panel.md)
- [IPlugin 接口](../core/plugin-system/iplugin.md)
