# PDL Knowledge 业务契约

本文冻结 Go、Python、前端共用的字段和状态。PDL 新接口使用本文契约；Go-Vue-Admin 旧系统接口保留原有数字业务码，不混入 PDL 响应。

## 标识、时间与命名

- 新知识库、文档、版本、分块、任务、会话、消息、引用和评测 ID 均为 UUID 字符串，JSON 使用小写 `snake_case`。
- 脚手架 `system_user.id` 保持既有无符号整数，跨库关联后不可变；不得把它改造成另一套用户 UUID。
- 时间一律 UTC，JSON 使用 RFC 3339，例如 `2026-12-02T03:00:00Z`。PostgreSQL 使用 `timestamptz`，MySQL 连接和服务器使用 UTC。
- 创建时间由服务端生成；客户端提交的时间、用户 ID、对象所属知识库和权限集合均不作为事实来源。

## 分页

请求：`page` 从 1 开始，默认 1；`page_size` 默认 20，范围 1–100。响应固定为：

```json
{"items":[],"total":0,"page":1,"page_size":20}
```

`total` 是同一过滤条件下的总数，不是当前页条数。越界页返回空 `items`，不报错。

## 角色与权限

| 契约角色 | 含义 |
| --- | --- |
| `system_admin` | 系统管理、全部知识库、模型配置、审计和评测 |
| `kb_admin` | 指定知识库的成员、文档、重建、停用和删除 |
| `editor` | 指定知识库的上传、重建和文档维护，不管理成员 |
| `reader` | 授权知识库问答及本人会话/引用 |
| `guest` | 只能登录，不自动获得知识库权限 |

浏览器提交的 `kb_ids` 只表示选择集合；实际使用集合必须是后端授权集合与该选择的交集。Go 每个请求执行对象级鉴权，AI 只接受 Go 计算后的当次授权快照。

## 文档与消息状态

文档内部状态固定为：`uploaded`、`queued`、`parsing`、`chunking`、`embedding`、`indexing`、`ready`、`failed`。

正常转换：

```text
uploaded → queued → parsing → chunking → embedding → indexing → ready
```

- 任一步都可进入 `failed`，必须同时有 `failure_reason`。
- `enabled=false` 表示停用，不是另一种解析状态；停用后立即退出检索。
- 重建创建新版本；新版本 ready 前继续使用旧 `current_version`，成功后原子切换。

消息 `outcome` 固定为：`answered`、`no_evidence`、`cancelled`、`failed`。处理中消息 `outcome=null`，不能用空字符串伪装终态。

## 错误契约

```json
{"code":"FORBIDDEN","message":"无该知识库权限","request_id":"33333333-3333-3333-3333-333333333333"}
```

| code | HTTP | 使用条件 |
| --- | ---: | --- |
| `UNAUTHORIZED` | 401 | 未登录、JWT 或服务令牌无效 |
| `FORBIDDEN` | 403 | 对象存在但调用者无权，包括混合集合全部无权 |
| `NOT_FOUND` | 404 | 对象不存在；已确认存在的越权对象仍用 403 |
| `VALIDATION_FAILED` | 400 | JSON、参数、分页或状态转换输入错误 |
| `UPLOAD_REJECTED` | 400 | 扩展名、MIME、大小、文件头或内容检查失败 |
| `PROVIDER_NOT_CONFIGURED` | 503；SSE 外层 200 | Chat/Embedding 未配置或仍为占位符；消息包含脱敏部署检查指引 |
| `PROVIDER_ERROR` | 502 | Chat/Embedding 上游超时、限流、非 200 或流中断 |
| `INTERNAL` | 500 | 未预期服务端错误；依赖健康暂不可用可用 503 |

错误必须带同一链路的 `request_id`，响应头同时带 `X-Request-ID`。日志不得包含服务令牌、JWT、DSN 密码或 Provider API Key。

## 问答与授权快照

请求：

```json
{
  "conversation_id":"44444444-4444-4444-4444-444444444444",
  "question":"员工年假如何计算？",
  "kb_ids":["55555555-5555-5555-5555-555555555555"]
}
```

`conversation_id` 为空时创建会话；`kb_ids` 不能为空。Go 校验会话归属并计算授权交集，AI 保存原始问题、改写问题及当次实际 `authorized_kb_ids` JSON 快照。撤权后历史引用重新鉴权，只显示来源不可访问，不返回原文。

知识库可选 `refuse_message`（最多 500 字）和 `refuse_guide`（最多 1000 字），空值使用默认拒答文案。知识库管理员和编辑者可修改这两个字段，名称/说明仍只允许管理员修改。Go 只在最终授权集合恰好一个知识库时传递该库文案；多库场景使用默认文案。文案不改变 `no_evidence` 判定或引用校验。

## SSE 事件与取消

事件顺序：

1. `meta`：会话和消息 ID，只发一次。
2. `token`：零到多个，按生成顺序发送，字段为 `text`。
3. `citations`：零或一次，只包含真实 `chunk_id` 和有序 `ordinal`。
4. `done`：成功终态，`outcome=answered|no_evidence|cancelled`；`no_evidence` 携带最终纯文本 `content`。
5. `error`：失败终态，字段为统一错误结构；发送后不再发送 `done`。

`no_evidence` 是正常完成，不是 `PROVIDER_ERROR`。引用编号只能由服务端映射到实际分块，禁止把 `[99]` 等模型文本直接当作真实引用。

用户取消时，浏览器取消 `fetch`，Go 将 request context 取消传给 AI，AI 同时取消上游 HTTP 流。已接收内容保存为 `cancelled`，随后尽可能发送 `done`；客户端已经断开时由服务端持久化终态，不依赖内存回调。Provider 失败保存 `failed` 并发送 `error`。已输出 token 后不得自动重放整次回答。

机器可校验的正常、错误和取消样例见 `tests/fixtures/contract-examples.json`。
