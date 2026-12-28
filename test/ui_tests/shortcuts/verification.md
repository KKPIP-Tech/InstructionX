# 快捷键回归

在 test 分支根目录，使用项目锁定的 PySide6 6.12.0 与真实桌面。行为说明和插件示例见[快捷键与插件命令](../../../docs/ui/shortcuts.md)。

```powershell
python -m pytest test/core/commands test/core/plugin/test_command_lifecycle.py test/ui_tests/shortcuts -q --tb=short -p no:cacheprovider
python scripts/smoke_shortcuts.py
python scripts/smoke_skills_panel_modes.py
python scripts/check_i18n_completeness.py
```

| 范围 | 收集数 | 主要检查 |
|---|---:|---|
| `test/core/commands` | 73 | 作用域、优先级、标准与系统键保护、单项恢复、桌面配置解析、注册与撤销、SQLite 和 JSON 写失败 |
| `test/core/plugin/test_command_lifecycle.py` | 11 | 构造与加载失败、旧接口和无桌面后端、替换与卸载前冻结 |
| `test/ui_tests/shortcuts` | 162 | 主窗口菜单、真实焦点、即时与异步保存、连续键、输入法、编辑器、蓝图、改键、启动恢复、重载回收和窗口直接销毁 |
| 合计 | 246 | 完整 pytest 还覆盖相关的主窗口、设置和插件管理回归 |

## 按键范围和命令反馈

- `test_settings.py` 按键帽内容区的可用宽度检查文字，覆盖多个平台备选键。另用包含斜杠的主键和十个备选验证窄屏、宽屏、计数、悬停及无障碍文本。

- `test_bindings.py` 将三种键组合成 12 个一段或两段的序列，分别放入窗口、插件 A、插件 B 三种作用域。用具体页面与可达输入的集合，独立验证生产比较函数对全部 1296 个有序对的分类和对称性。
- `test_feedback.py` 对当前后端连续执行两次真实保存并切页，检查键盘焦点与提示归属。另验证 Wayland 的窗口内提示不会产生独立工具窗口，长文案收紧高度，旧计时器不关闭新提示。

## 按事件顺序回放

`test_event_orders.py` 在三个 pytest 用例内枚举有限顺序，使用同一窗口反复加载假插件。每一组顺序的集合都已与 `check-invariants` 的 `event_orders.py` 输出进行比对。正常运行只需要项目测试环境。

| 验证对象 | 顺序数 | 约束与断言 |
|---|---:|---|
| 在途保存 | 120 | 撤销早于重载，重载早于再次请求。修改、切页和完成可以插入任意位置。核对调用次数、忙状态、版本和反馈目标 |
| 改键转移 | 120 | 预览、确认、应用按序执行。注入写失败、外部写入和插件重载。每步核对磁盘、已确认的配置与真实 QAction |
| 两段按键 | 180 | 首段早于续键，超时事件早于旧计时器回调。重载和焦点切换位置自由。每步核对等待状态及收到调用的实例代次 |

这些数字表示离散事件的排列数。它们不包含任意线程指令交错。`test_async_save.py` 还会单独检查工作线程和 GUI 线程，`test_chords.py` 使用真实计时器核对截止时间。

## 隔离与平台

- `unshown_desktop` 创建尚未显示的主窗口，供首次全屏启动使用。`desktop` 等待普通窗口真正激活。不要以隐藏已显示的窗口代替首次启动。
- 主窗口使用隔离的插件和数据服务。测试复制粘贴时用内存替身，测试写入失败时用临时目录。不要指向个人配置、数据库或真实插件目录。
- Linux 在可用的 X11 和 Wayland 会话中分别使用 `QT_QPA_PLATFORM=xcb` 和 `QT_QPA_PLATFORM=wayland`。在 WSL 的 DrvFS 上可添加 `--capture=sys` 避免文件描述符捕获依赖的临时文件截断失败。
- 另在目标设备人工核对桌面自行设置的全局键、输入法、非美式键盘与触控。macOS 需验证 ⌘S 等原生显示及真实操作。Qt 合成按键、触摸事件和策略表测试仅验证应用收到事件后的处理逻辑。

涉及生命周期变化时同时运行 `python scripts/validate_plugin_contracts.py` 和 `python -m pytest test/ -q --tb=short -p no:cacheprovider`。
