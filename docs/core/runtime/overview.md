# 运行时专项索引

本文档汇总当前架构中影响启动、关闭、更新、凭据安全和进程边界的运行时模块。具体 API 以源码和链接的专项文档为准。

## 模块索引

| 能力 | 实现位置 | 当前行为与边界 |
|------|----------|----------------|
| 应用关闭协调 | `core/application_lifecycle.py` | 按外部调用、后台任务、MCP、插件、LLM、数据层和 UI 的顺序执行有界关闭，并返回结构化报告。 |
| 外部 Watchdog | `core/external_watchdog.py` | 校验严格心跳，只执行显式退出或重启配置。Windows 终止操作有界。 |
| 进程控制 | `core/process_control.py` | 提供跨平台进程存活、退出码、等待和终止原语。 |
| 可选插件宿主 | `core/plugin_host/` | 受支持的无 UI Service/API 可在独立子进程中运行。默认 PluginManager 仍在同进程加载插件。 |
| 框架更新 | `core/framework_update/` | 手动读取 GitHub Release 时间线，定位当前版本，经用户确认后调用原生 Setup 按 Tag 升级。 |
| GitHub 凭据 | `core/github/` | 多 Key、默认 Key、仓库可见性和来源绑定由 KeyManager、KeyStore 与平台 SecretVault 协作完成。Token 不写入明文配置。 |
| 服务健康 | `core/plugin/service_health.py` 与 `core/interfaces/health.py` | 按插件和能力聚合健康状态、错误分类、恢复建议和脱敏关联 ID。 |

## 设计边界

- 应用关闭使用统一截止期，后台线程和子进程必须在截止期内协作退出，超时结果写入关闭报告。
- PluginHost 用于限制插件崩溃、死循环和协议故障的影响范围。子进程仍以当前用户权限运行，不提供安全沙箱能力。
- 在「编辑 → 设置 → 关于」手动检查框架更新。检查结果包含已发布和预发布 Release，升级前需要用户确认目标 Tag。
- GitHub Token 通过 Windows DPAPI 或 macOS Keychain 保存。配置文件只保存元数据或受保护引用，旧格式只在读取时兼容。
- 健康快照和框架事件用于本地故障定位，不替代插件业务审计或外部可靠消息队列。

## 相关文档

- [可选插件进程隔离与外部 Watchdog](../../architecture/plugin-isolation.md)
- [系统架构概述](../../architecture/overview.md)
- [模块依赖关系](../../architecture/module-dependencies.md)
- [原生 Setup / TUI](../../tui-setup.md)
- [可观测性与框架事件](../observability/overview.md)
- [插件安装器](../plugin-system/plugin-installer.md)
