# Chat Provider 配置与切换

## 显式 Profile

业务代码只使用 OpenAI 兼容消息和 SSE，不根据 `base_url` 推断厂商。以下环境变量共同组成 Chat Profile：

| 变量 | 说明 |
| --- | --- |
| `PDL_CHAT_VENDOR` | `aliyun`、`deepseek` 或 `openai_compatible` |
| `PDL_CHAT_BASE_URL` | OpenAI 兼容 API 根地址，适配器追加 `/chat/completions` |
| `PDL_CHAT_API_KEY` | 只写入本地 `deploy/.env`，不得提交或写日志 |
| `PDL_CHAT_MODEL` | 厂商实际模型名，运行消息记录该值 |
| `PDL_CHAT_THINKING_MODE` | `disabled` 或 `enabled`；首版使用 `disabled` |
| `PDL_CHAT_TEMPERATURE` | 可选；留空不发送，思考模式不发送 |

参数矩阵：

| Profile | 非思考参数 | 温度 | 流式用量 |
| --- | --- | --- | --- |
| 阿里云 | `enable_thinking=false` | 仅显式配置时发送 | `stream_options.include_usage=true` |
| DeepSeek | `thinking={"type":"disabled"}` | 仅显式配置且非思考时发送 | 同上 |
| 通用 OpenAI 兼容 | 不发送厂商扩展字段 | 仅显式配置且非思考时发送 | 同上 |

DeepSeek 参数依据官方 [Chat Completions API](https://api-docs.deepseek.com/api/create-chat-completion/) 和 [Thinking Mode](https://api-docs.deepseek.com/guides/thinking_mode/)。

## 切换到 DeepSeek

1. 在 DeepSeek 开放平台创建 API Key。
2. 只修改本地 `deploy/.env` 的 Chat 段，不修改 Go、问答业务代码或 Embedding 段：

```bash
PDL_CHAT_VENDOR=deepseek
PDL_CHAT_BASE_URL=https://api.deepseek.com
PDL_CHAT_API_KEY=填写本地密钥
PDL_CHAT_MODEL=deepseek-flash
PDL_CHAT_THINKING_MODE=disabled
PDL_CHAT_TEMPERATURE=
```

3. 重启 AI 服务，运行同一组真实链路验收：

```bash
tests/acceptance/provider-recovery.sh
```

4. 记录厂商、模型、请求参数快照、Token 用量、首 Token/总延迟、取消和故障结果，与阿里云结果对比。报告不得包含 API Key、完整问题/回答或文档内容。

## 切回阿里云

恢复原 Chat Profile，保持 `PDL_CHAT_VENDOR=aliyun` 和 `PDL_CHAT_THINKING_MODE=disabled`，重启后再次运行同一组验收。不要仅替换 base URL，否则厂商扩展字段会不一致。

## 当前验证状态

- Profile 请求矩阵：阿里云、DeepSeek、通用 OpenAI 兼容的单测通过；覆盖流式/非流式、非思考、思考、温度省略和用量解析。
- 真实阿里云基线：2026-12-03 通过真实 Chat 链路验收，事件顺序、引用、授权快照、用量和延迟均正常；实测首 Token 632ms、总延迟 762ms。
- 真实 DeepSeek 对照：已通过第二 Provider 切换验收，覆盖完整问答/引用、取消恢复、故障矩阵和 30 条金标准。2026-12-03 本次双跑中，两家 Recall@5=95%、拒答率=100%、引用映射率=100%；DeepSeek 首 Token 平均快 128.33ms，总延迟平均慢 44.2ms。发布摘要见 `docs/release.md`。
