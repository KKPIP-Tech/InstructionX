# InstructionX LLM 2.0 目标架构

> 状态：分阶段实施中。P1 契约层、P2 Request Runtime、P3 Usage 归一化和
> P5 Session/Turn、工具调用关联已落地，UI 三级统计和协议扩展仍按后续阶段实施。
>
> 本文描述请求级 Runtime、Session、Turn、Usage Analytics 的目标结构，并标注
> 已经落地的运行时边界。当前已实现行为仍以代码和对应 API 文档为准。

## 1. 目标

InstructionX 的 LLM 子系统向插件提供稳定的统一服务，同时把一次用户交互
中发生的每次实际模型调用完整记录下来。目标结构采用以下层级。

```text
Session
└── Turn
    ├── LLM Request
    │   ├── Request Attempt 1
    │   ├── Request Attempt 2
    │   └── Request Attempt 3
    ├── Tool Execution
    └── LLM Request
```

一条用户消息可能触发多个 LLM Request。工具调用、MCP 调用和重试都不得
被压缩成一条只代表最终回答的统计记录。

## 2. 逻辑模块

| 模块 | 责任 |
|---|---|
| `LLMPluginService` | 插件公共门面，保持 `ILLMService` 兼容 |
| Provider Registry | Provider 实例、协议、模型目录和能力描述 |
| Request Runtime | `core/llm/request_runtime.py` 负责请求生命周期、流式指标、取消、错误和 Attempt |
| Protocol Adapter | 协议请求、响应和 Usage 解析 |
| Session Context | `LLMSessionRecord`、`LLMTurnRecord` 与 Conversation ID、Turn ID 关联 |
| Usage Normalizer | `RequestRuntime.normalize_usage` 负责 Token、缓存、Reasoning、费用和来源规范化 |
| Persistence | `core/llm/request_record_store.py` 以独立 SQLite WAL 数据库增量持久化 Request 和 Attempt |
| Usage Analytics | `LLMAnalytics` 提供 Session、Turn、Request 的只读统计查询 |

这些是逻辑职责边界，不要求为每个职责创建一套继承体系。现有
`LLMProvider`、`ConversationManager`、`UsageRecordStore` 和 Provider 适配器
继续通过兼容层逐步演进。

## 3. Provider 与 Protocol

Provider ID 是稳定的实例标识。Protocol 描述请求协议，Adapter 描述协议
实现或厂商特殊行为。

目标协议包括：

- OpenAI Chat Completions
- OpenAI Responses
- Anthropic Messages
- Gemini API
- Native

DeepSeek、SiliconFlow、OpenRouter 和企业内部网关等兼容同一协议的服务，
优先共享协议 Adapter。Ollama、MiniMax 等具有特殊端点或特殊响应语义的
服务，可以保留 Native Adapter。

## 4. 请求快照

请求开始时捕获不可变的 `RequestConfigSnapshot`，至少包含：

- Provider ID
- Protocol
- Adapter
- Model ID
- Base URL
- 配置版本
- 模型能力和上下文配置
- 定价快照
- 凭据引用或不可逆指纹

API Key 不写入请求记录。配置发生变化时，新请求使用新快照，已经开始的
请求继续使用原快照。

## 5. 兼容策略

以下类型和接口继续保留：

- `ILLMService`
- `LLMPluginService`
- `Conversation`
- `UsageInfo`
- `UsageRecord`
- `CacheInfo`
- `LLMProvider`

新请求级类型通过兼容转换连接旧类型。旧 `Conversation` 作为插件可见的
会话视图，内部逐步增加 Session、Turn 和 Request 关联。

## 6. 持久化方向

逻辑实体包括：

- `llm_sessions`
- `llm_messages`
- `llm_requests`
- `llm_request_attempts`

当前项目的 Conversation 和 Usage 数据库继续保持原有格式，Request 和 Attempt
使用独立的 `data/llm_requests.db`。数据库首次启动自动创建 schema v1，后续
schema 变更必须新增迁移。旧数据不被重新解释为缺失的精细 Usage。

## 7. 实施顺序

1. 冻结公共接口和旧数据兼容边界。
2. 建立 `LLMUsage`、`LLMRequestRecord` 和 `LLMRequestAttempt`。
3. 接入同步、异步和流式 Request Runtime（已完成 P2）。
4. 持久化 Request 和 Attempt（已完成 P2）。
5. 统一 Provider Usage、缓存和费用来源（已完成 P3）。
6. 建立 Session、Turn 和工具调用关联（已完成）。
7. 提供 Analytics 查询接口（已完成基础查询，UI 接入仍在完善）。
8. 在现有 UsagePanel 上增加三级统计。
9. 增加协议 Adapter 和 Custom Provider 能力。

## 8. 验收原则

- 每次真实模型调用都有 Request ID。
- 每次实际发送尝试都有 Attempt ID。
- 失败、取消、无 Usage 和流式中断都保留记录。
- `None` 表示未知，`0` 表示明确为零。
- Reasoning Token 不重复计入 Output Token 之外。
- 缓存数据不可用时展示 `N/A`。
- 历史费用依赖请求时的定价快照。
- 进行中的请求不受 Provider 配置替换影响。
- 旧插件公共接口和旧历史数据继续可用。

P2 当前入口覆盖 `LLMProvider.chat`、`stream_chat`、`embed`、`async_chat`、
`async_stream_chat` 和 `async_embed`。同步/异步 BaseProvider 的重试回调会为
重试创建新的本地 Attempt，远端 request ID 仍可保持同一逻辑请求关联。旧的
`UsageRecordStore` 写入路径继续保留，用于兼容既有用量面板和插件调用。

P3 的 Provider Usage 读取保留缓存字段、Reasoning Token、费用来源和未知值。
当 Provider 没有费用但请求快照有完整定价时，Runtime 以快照计算费用并标记
`reconstructed`。P5 在 ConversationManager 的同步和流式轮次生成 Turn ID，
工具循环可以显式复用 Turn ID。请求开始时原子递增 Session/Turn 计数，终态
同步到 Turn 记录，并累计 Request 的工具调用数量。`LLMAnalytics` 提供
Session、Turn、Request 查询与汇总，对未知 Usage、TTFT、Decode 速度和缓存
命中率保持 `None`，不把缺失数据当成零。图像生成和语音合成也通过同一个
Runtime 获得 Request ID。
