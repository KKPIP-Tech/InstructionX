# LLM Request 与 Usage 契约

> 状态：分阶段实施中。`LLMUsage`、Request/Attempt 序列化、SQLite 持久化和
> LLMProvider 入口接入已完成，Usage 归一化和 Analytics 查询仍在后续阶段。
>
> 本文规定请求级统计的字段语义。当前代码中的旧 `UsageInfo` 和
> `UsageRecord` 通过兼容层继续使用。

## 1. Request 和 Attempt

`request_id` 标识一次逻辑模型请求。一次逻辑请求可能由于重试产生多个
实际网络尝试。

`attempt_id` 标识一次实际发送尝试。重试可以复用远端 `X-Request-ID`，但
本地每次尝试必须拥有不同的 `attempt_id`。

Request 开始时立即写入 `data/llm_requests.db`，后续状态更新使用同一
`request_id` upsert。异常、取消、无 Usage 和流式中断都保留 Request 行，
Attempt 行记录已完成或失败的实际发送。

| 字段 | 含义 |
|---|---|
| `session_id` | 关联的 Session，无会话调用可以为空 |
| `turn_id` | 关联的一次用户交互，无会话调用可以为空 |
| `request_id` | 一次逻辑模型调用的稳定 ID |
| `attempt_id` | 一次实际网络发送的稳定 ID |
| `provider_id` | 请求发生时解析出的 Provider 实例 ID |
| `model_id` | 请求发生时使用的模型 ID |
| `status` | 创建、执行中、成功、失败、取消或部分完成 |

## 2. Token 语义

| 字段 | 含义 |
|---|---|
| `uncached_input_tokens` | 未缓存输入 Token |
| `cache_read_tokens` | 从缓存读取的输入 Token |
| `cache_write_tokens` | 写入缓存的输入 Token |
| `input_total_tokens` | 三类输入 Token 之和 |
| `output_tokens` | 输出 Token 总量 |
| `reasoning_tokens` | Output 的子集 |
| `total_tokens` | 输入总量加 Output |

`None` 表示未知或 Provider 没有报告。`0` 表示 Provider 明确报告为零。

只有在三类输入 Token 都具备明确语义时，才能计算：

```text
input_total_tokens = uncached_input_tokens
                     + cache_read_tokens
                     + cache_write_tokens
```

Reasoning Token 不得再次加到 `output_tokens` 外面。

## 3. Usage 来源

| 来源 | 语义 |
|---|---|
| `provider_reported` | Provider 直接报告 |
| `reconstructed` | 根据可靠的权威字段重构 |
| `tokenizer_estimated` | 使用 tokenizer 估算 |
| `partial` | 流式或中断路径只取得部分数据 |
| `unavailable` | Provider 未提供或字段语义不明 |
| `legacy` | 旧记录无法拆分为新字段 |

估算值不能伪装成真实计费数据。历史 `input_tokens` 默认作为输入总量
保存，不自动解释为未缓存输入。

## 4. 缓存命中率

当三类输入 Token 都已知时：

```text
cache_hit_rate = cache_read_tokens
                 / (uncached_input_tokens
                    + cache_read_tokens
                    + cache_write_tokens)
```

数据不足时，命中率为不可用。界面显示 `N/A` 或等价的本地化文案。

请求数命中率与 Token 命中率是两个独立指标，不能混用。

## 5. 性能指标

请求记录保存以下时间点：

- `started_at`
- `first_token_at`
- `completed_at`

派生指标如下：

```text
TTFT = first_token_at - started_at
Total Latency = completed_at - started_at
Decode Duration = completed_at - first_token_at
Decode Speed = output_tokens / Decode Duration
End-to-End Speed = output_tokens / Total Latency
```

非流式请求无法取得真实首 Token 时间时，TTFT 保持不可用。Session 级速度
使用所有有效请求的输出 Token 总量除以 Decode Duration 总量。

## 6. 费用

请求快照保存请求开始时可取得的模型定价字段和配置版本。价格缺失时保留
不可用语义，后续 Analytics 不得用当前配置回填历史费用。

历史请求费用不随当前模型价格修改而变化。Provider 报告费用时标记为
Provider Reported，框架根据价格和 Token 计算时标记为 Estimated。

## 7. 隐私和安全

- Request 记录不得保存完整提示词。
- Usage 原始字段必须经过脱敏后保存。
- API Key 不写入 Request Config Snapshot。
- 凭据只保存引用或不可逆指纹。
- 错误信息不得包含完整 API Key 或 Authorization Header。

## 8. 兼容迁移

旧 `UsageInfo` 的 `cache_creation_tokens` 对应新契约的候选
`cache_write_tokens`。只有旧记录同时明确提供缓存读取和缓存写入时，才可
计算 `uncached_input_tokens`。其余旧记录保留 `input_total_tokens`，并将
来源标记为 `legacy`。
