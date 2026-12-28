# 快捷键与插件命令

从 **编辑 → 设置… → 快捷键** 打开。这里列出框架操作、当前以及其他已加载插件的命令和本机的标准编辑键。打开列表不会创建插件页面。快捷键限于当前主窗口，不在系统后台监听。

## 先找到要改的键

1. 按名称、插件、命令 ID 或按键文字搜索。也可以选择「按键查找」直接按下组合键。只录入首段就能查到以它开头的连续键。
2. 点击「编辑」或「设置」。选择「更改」替换一条，或「添加备选键」保留当前按键。每条最多两段。按回车或点击「完成」确认，Esc 先退出录制。录制不会执行保存或其他业务操作。
3. 查看默认键、该范围的生效键和冲突说明。转移按键时先核对受影响的所有命令。将框架键转给一个插件可能会移除所有页面的原框架键。确认只更新草稿。
4. 点击「应用」。写入成功后才切换窗口键。离开有修改的页面时可以保存、放弃或继续编辑。

例如，将插件管理从 `Ctrl+P` 换为 `F8`，再添加 `F7, Ctrl+F`。可用时，按一次 F8 或依次按 F7、Ctrl+F 都能打开插件管理。逗号分隔顺次操作，界面上的斜杠区分备选键。空间不足时，主键旁的 `(+2)` 表示还有两条备选，悬停可查看完整列表。若系统或其他操作占用示例键，请换一个可用键。

「移除」删除一条备选。「全部解绑」让命令只保留菜单入口。「恢复默认」让它重新跟随开发者的默认值。如果原键已转给其他命令，单独恢复可能产生新冲突。先移除另一方的占用，或从原命令录制该键并确认转移。「恢复全部默认」同时恢复等待时间，保留暂时缺失的命令记录。确认插件不再使用后，可在该条记录上选择「清理」。

## 默认键和固定操作

| 操作 | 默认按键 | 行为 |
|---|---|---|
| 保存当前工作 | Windows、Linux 通常为 Ctrl+S，macOS 通常为 ⌘S | 固定。仅已成功挂载且主动声明保存的插件接收 |
| 撤销、重做、复制、粘贴、剪切、全选、查找等 | 使用平台标准键，例如 Ctrl+Z | 固定。由焦点控件处理，不广播给插件 |
| 全屏 / 显示技能面板 | F11 / F12 | 固定。只切换当前布局，不改启动偏好 |
| 插件管理 / Provider 设置 | Ctrl+P / Ctrl+L | 可编辑。Provider 直接进入设置页 |
| GitHub Key 管理、从 GitHub 安装插件、设置 | 默认未绑定 | 可编辑，保留「编辑」菜单入口 |
| 当前插件操作 | 插件声明的按键 | 可编辑。只在该插件挂载时生效，解绑或冲突后仍可点菜单 |

**没有键盘也可以恢复窗口。** 全屏时轻触、点击或悬停在屏幕顶部中央，可以显示已隐藏的技能面板或退出全屏。空白工作区也提供面板恢复链接。系统占用固定键时，设置显示原因，窗口仍保留菜单路径。

## 冲突、焦点和连续键

- 框架的「全局」范围指主窗口的所有页面。不同插件不同时占用工作区，可以复用同一键。暂时禁用或忙碌不会让一个冲突操作取得执行权。
- 同范围内完全相同的键、单段与连续键首段相同都会冲突。`F7, Ctrl+F` 和 `F7, Ctrl+C` 可以并存。已有绑定按固定键、用户覆盖、框架默认、插件默认的顺序判断。同优先级冲突时，两条相撞的键都暂停，其他备选仍可用。切换插件会按该页面重新计算。
- 连续键第一段只显示后续选择，等待默认 1.5 秒，可调到 3 秒。只有完整匹配才执行。Esc、超时、失焦、切页、打开设置、托盘隐藏、重载、改键或退出都会取消等待。旧计时器不会终止新一轮。
- 已经进入等待时，可用 Ctrl+F 或 Ctrl+C 作为明确声明的第二段。按其他受管组合键会取消并提示，本次不执行其他操作。普通文字和未命中的局部键仍交给原控件，长按不重复执行。
- 切换工作区会清除上一页的命令提示。Wayland 会话在主窗口内显示提示，避免通知窗口夺走键盘焦点。
- 输入法合成、密码框、按键录制器和识别出的原生子视图优先。局部快捷键、代码编辑器查找替换、蓝图删除和撤销等保留原路径。焦点移到技能按钮后，保存对象仍是当前工作区。

### 平台差异

存储使用 Qt `PortableText`，显示使用 `NativeText`。例如可移植写法中的 `Ctrl` 在 macOS 对应 Command。标准保存使用 Qt 为当前平台返回的全部按键。详见 [Qt QKeySequence](https://doc.qt.io/qt-6/qkeysequence.html)。

| 环境 | 处理 |
|---|---|
| Windows | 排除 Windows 键、任务切换、关闭窗口等组合。保守避让可能代表 AltGr 的 Ctrl+Alt。参见 [Windows 快捷键](https://support.microsoft.com/en-us/windows/keyboard-shortcuts-in-windows-dcc61a57-8ff0-cffe-9796-cb9706c75eec) |
| macOS | 保护 Command+Tab、Command+Q、截屏、聚焦搜索等常用组合，避免单独使用 Option 加文字键。参见 [Mac 键盘快捷键](https://support.apple.com/zh-cn/102650) |
| Linux，X11 和 Wayland | 排除 Super、桌面切换、启动器、虚拟终端切换和 AltGr 等组合。若 Qt 把 Ctrl+K 定义成删除到行尾，文本控件保留该键。连续键可以另设 F7 作为首段。参见 [GNOME 快捷键](https://help.gnome.org/gnome-help/shell-keyboard-shortcuts)和 [KDE KRunner](https://docs.kde.org/stable_kf6/en/plasma-desktop/plasma-desktop/krunner.html) |

识别出 GNOME 或 KDE Plasma 时，启动和进入快捷键设置会在后台检查已知桌面配置。GNOME 用 [GSettings](https://docs.gtk.org/gio/command-gsettings.html) 读取常用绑定和自定义项的 `binding`，Plasma 读取配置目录的 `kglobalshortcutsrc`。读取不完整时保留之前确认的占用并提示。不会注册系统热键或修改桌面设置。

系统、窗口管理器、输入法及其他应用的自定义按键无法完整枚举。系统先截获的按键可能到不了 Qt。请在设备上核对目标桌面和键盘布局。可切换到菜单，或为可编辑操作添加备选。

## 插件开发

### 最小接入路径

在构造器或 `on_plugin_loaded()` 中选择一处注册。管理器已在加载钩子前设置 `self._services`。无参构造、原有抽象方法和插件目录约定保持不变。没有命令服务时继续使用原按钮和局部监听。以下示例把接入逻辑放在独立控制器中，适用于已有插件。它不会创建控件，也不需要向框架注册新的工具。

```python
from core import interfaces as api


def write_snapshot(write, text):
    """write 负责真实持久化，失败时抛出异常。此函数可在线程池运行。"""
    write(text)
    return api.CommandResult(api.CommandStatus.SUCCESS)


class NoteActions:
    """单文档控制器示例。只在 GUI 线程读取 text 和 revision。"""

    def __init__(self, services, write, executor=None):
        self.commands = getattr(services, "commands", None)
        self.write = write
        self.executor = executor
        self.text = ""
        self.revision = 0
        self.writable = True
        self.handles = []
        if self.commands is not None:
            self.handles.append(self.commands.provide_save(
                self.save, enabled_when=lambda: self.writable,
            ))
            self.handles.append(self.commands.register(
                "trim", title="去掉首尾空白", title_key=("notes", "trim"),
                handler=self.trim, enabled_when=lambda: self.writable,
                default_bindings=("F8", "F7, Ctrl+F"),
            ))

    def edit(self, text):
        """真实插件在文档内容变化时更新修订号。"""
        self.text = text
        self.revision += 1

    def set_writable(self, allowed):
        """切换只读状态后请求刷新。"""
        self.writable = bool(allowed)
        if self.commands is not None:
            self.commands.invalidate()

    def trim(self, context):
        """通过控制器修改当前文档，界面可订阅模型变化。"""
        trimmed = self.text.strip()
        if trimmed == self.text:
            return api.CommandResult(api.CommandStatus.NO_CHANGES)
        self.edit(trimmed)
        return api.CommandResult(api.CommandStatus.SUCCESS)

    def save(self, context):
        """快写同步返回，慢写只向工作线程提交快照和独立的存储函数。"""
        text, revision = self.text, self.revision
        if self.executor is None:
            return write_snapshot(self.write, text)
        future = self.executor.submit(write_snapshot, self.write, text)
        return api.PendingCommand(
            context.request_id, future, is_current=lambda: self.revision == revision,
        )

    def dispose(self):
        """撤销声明，重复调用也安全。"""
        for handle in self.handles:
            handle.dispose()
        self.handles.clear()
```

在插件加载钩子中创建 `self.actions = NoteActions(self._services, self.store.write, self.executor)`，在卸载钩子中调用 `self.actions.dispose()`。例子里的 `write` 接受字符串，成功后返回，失败时抛出异常。异步版本要求它可以在线程池中独立运行，不持有控件。`executor` 由插件生命周期管理，快速同步写入可省略。示例中的 `notes/trim` 可在插件语言包定义，缺词时使用回退标题。

在仓库根目录打开 Python，执行上面的定义，再运行下面的片段即可验证一次实际加载和一次异步写入。这里用列表模拟存储，`CommandRegistry` 仅在示例里模拟桌面宿主，真实插件只使用注入的服务。

```python
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from core.commands.registry import CommandRegistry

writes = []
host = CommandRegistry(lambda: None)
with ThreadPoolExecutor(max_workers=1) as pool:
    with host.loading("note-example") as batch:
        services = SimpleNamespace(commands=batch.commands)
        note = NoteActions(services, writes.append, pool)
        batch.publish(note)

    note.edit("  draft  ")
    entries = {item.id: item for item in host.entries(batch.owner)}
    trim = entries["plugin/note-example/trim"]
    context = api.CommandContext(trim.id, "r1", "action", batch.owner, 1, None)
    assert trim.handler(context).status == api.CommandStatus.SUCCESS
    save = entries["workspace.save"]
    context = api.CommandContext(save.id, "r2", "action", batch.owner, 1, None)
    pending = save.handler(context)
    note.edit("next")
    assert pending.completion.result().status == api.CommandStatus.SUCCESS
    assert writes == ["draft"] and not pending.is_current()
    note.set_writable(False)
    assert not save.enabled_when()
    note.dispose()
    assert not host.entries(batch.owner)
    host.revoke("note-example", note)
```

上面的无界面片段用 `None` 代替未访问的根控件，只在独立演示中等待任务结果。桌面处理器总是收到真实的 `context.root`。GUI 线程不可等待慢任务。运行 `python scripts/smoke_shortcuts.py` 可在隔离的真实窗口中检查按键和菜单。

### 注册与回执契约

| 接口 | 约定 |
|---|---|
| `provide_save(handler, *, enabled_when=None)` | 每个插件至多声明一次保存。框架替当前工作区选择实例，插件负责选择其中的文档、保存路径和写入方式 |
| `register(local_id, *, title, handler, title_key=None, default_bindings=(), enabled_when=None)` | 本地 ID 以英文字母、数字或下划线开头，其后还可用点和连字符。标题必填，翻译键是组名和键名。每个默认绑定都是一条完整序列 |
| `enabled_when()` 与 `invalidate()` | 谓词须快速同步返回 `bool`。页面状态改变时请求重新求值。处理器执行前会复查目标与条件 |
| `Registration.dispose()` | 两种注册都返回句柄。可单独撤销，旧句柄不会影响新加载的实例。撤销后重新声明要等下次加载 |
| `CommandContext` | `command_id`、`request_id`、`source`、`owner`、`revision`、`root`。菜单和按键共用动作，来源为 `action`。`revision` 是工作区挂载版本，文档修订号由插件维护 |
| `CommandResult(status, message=None)` | `SUCCESS`、`NO_CHANGES`、`CANCELLED`、`FAILED`。取消不显示成功提示。消息只写可公开的用户说明，不放原始异常或密钥 |
| `PendingCommand(request_id, completion, is_current=None)` | 使用本次请求号和 `concurrent.futures.Future[CommandResult]`。仅在写入真正结束或确认取消后完成。可选的 `is_current` 在 GUI 线程核验文档快照 |

**从旧插件迁移。** 在确认 `getattr(services, "commands", None)` 可用后，撤掉已迁移操作的重复 `QShortcut`、`QAction` 或私有键盘监听。旧宿主保持原路径。不需要接入的编辑器局部操作可继续使用。在兼容旧宿主的模块里，示例通过 `api` 延迟访问新增类型。没有服务时不要无条件导入新版专有符号。宿主无法可靠识别所有第三方私有事件过滤器。

**异步写入。** GUI 线程先取得文档 ID、修订号和不可变快照，工作线程只写快照。多文档插件在 `is_current` 中同时核对文档 ID 和修订号。宿主只控制自己的提示，插件更新“已保存”标记前也要自行复核。返回 `None`、只发出信号、提交任务或抛出异常都不会被当成保存成功。切页、卸载或重载后，旧结果不会更新新页面。同一安装 ID 下的同一操作要等上次写入终止后才能再次执行。迟迟未完成时请先核对任务状态，框架不会自动重试。

## 框架维护与配置恢复

- `core/commands/` 负责不依赖 Qt 的命令声明、执行互斥、冲突判定、设置草稿和持久化。`ui/shortcuts/` 负责 Qt 编解码、焦点、桌面检查、菜单、挂载和输入，`ui/settings/shortcuts/` 负责设置页。桌面命令独立于 `service_api`、MCP 和 LLM 工具。
- `PluginManager` 在构造前提供本次加载的门面。加载成功后整体发布，失败时撤回本次声明。按安装 UUID、加载代次、注册序号和挂载版本复核目标，不为保存重新调用 `get_widget()`。旧菜单选择不能重定向到新页面。参见[工作区](work-area.md)。
- DataProvider 在 `__app_config__` 的 `PRIVATE` 命名空间以 `notify=False` 保存 `shortcut_bindings`。持久化使用稳定 ID，例如 `plugin/<安装 UUID>/trim`。改名、切换语言、同 UUID 升级不会丢失覆盖。不同安装不会根据同名插件继承旧配置。
- 下面是数据形状示例。缺少某操作表示继承，空数组显式解绑，非空数组整体替换默认列表。等待时间缺省为 1500 毫秒。受保护键的配置覆盖会被隔离。

```json
{
  "version": 1,
  "overrides": {
    "app.plugins.manage": ["F8", "F7, Ctrl+F"],
    "app.settings.providers": []
  },
  "timeout_ms": 3000
}
```

应用前再次检查命令目录、当前存储快照和冲突。写入失败保留原绑定及草稿，检查磁盘和权限后可重试。窗口安装失败会尝试恢复旧绑定和旧存储。如果补偿也失败，设置会明确提示磁盘与当前按键可能不一致。配置被外部修改时，请重启后核对。损坏的单条记录可单独清理。未来版本或整体损坏时保留原值，回退到只读默认键，先备份再恢复。

参见[设置](settings.md)、[主窗口](main-window.md)、[插件管理器](../core/plugin-system/plugin-manager.md)与[插件开发指南](../core/plugin-system/plugin-development.md)。
