# 跨服务补偿与持久化设计

所有补偿任务必须落数据库。进程内存、channel、goroutine 和本地临时文件不是任务事实来源；进程重启后必须能从未完成任务继续。

## 持久化任务基线

Go/MySQL 后续增加 `compensation_task`：`id` UUID、`type`、`object_id`、`payload` JSON、`status`、`attempts`、`max_attempts`、`next_retry_at`、`last_error`、`request_id`、时间字段。状态为 `pending|running|retry|done|dead`；同一 `type+object_id` 的活动任务唯一。

AI/PostgreSQL 复用 `ingest_job` 处理索引，使用 `evaluation_run` 持久化评测运行。内网写操作增加持久化幂等记录：`idempotency_key`、`request_hash`、`response_json`、`status`、时间字段；键唯一，同键不同请求体必须拒绝。

Worker 使用事务和 `FOR UPDATE SKIP LOCKED` 领取任务，租约到期可接管。默认最多 3 次，指数退避；超过上限进入明确的 `dead|failed` 并保留原因，不无限重试。

## 上传成功但 AI 登记失败

1. Go 完成对象级权限和文件校验，以 UUID `object_key` 上传私有 MinIO。
2. Go 携带幂等键调用 AI 创建 `document/document_version/ingest_job`。
3. AI 超时或明确失败时，Go 在同一请求内尝试删除刚上传对象。
4. 删除结果无法确认时，Go 写入 MySQL `compensation_task(type=upload_orphan_cleanup)`，记录 object key 和 request ID。
5. Worker 重试删除；对象已不存在视为幂等成功。超过上限进入 `dead`，保留任务供人工处理，不删除审计。

MinIO 上传结果未知时不得直接新建另一个对象重复上传；先按 object key 查询。任何路径都不依赖请求结束后的内存回调。

## 知识库删除

1. Go 事务内将知识库标为 `deleting`，阻止新上传、重建和问答，并写持久化删除任务。
2. Go 以幂等键调用 AI 删除文档、分块、索引任务、会话引用可访问性和 MinIO 对象；历史审计保留。
3. AI 按文档记录持久化清理进度，每批提交；重复请求从已记录进度继续。
4. AI 全部完成后 Go 删除成员关系和知识库记录，将补偿任务标为 done。
5. 任一步失败保持 `deleting` 并退避重试；不得提前恢复可问答状态，不依赖跨数据库事务。

## 重复重建与内网幂等

- 同一文档同一时间只允许一个活动版本任务，重复点击返回已有 `job_id`。
- `(document_id,version)`、`(document_version_id,content_hash,chunk_index)` 数据库约束兜底。
- 内网 mutation 必须带 `Idempotency-Key` 和 `X-Request-ID`。同键同请求返回首次持久化响应；同键不同 body 返回 `VALIDATION_FAILED`。
- Worker 崩溃后租约过期才允许接管；旧 Worker 通过版本和唯一约束不能双写。

## Worker 与评测重启

索引 Worker 崩溃：任务保持 `running` 至租约到期，另一 Worker 领取并继续；已完成分块按幂等约束跳过。永久失败保存 `failure_reason`。

评测创建时先写入 `evaluation_run(config_snapshot,status=queued)` 再返回 `run_id`。Worker 从 PostgreSQL 领取，逐用例持久化结果和指标进度；重启后继续 queued/running 运行。无法继续时标为 failed 并保存原因，不能只留内存任务。Fake Provider 结果必须标记 `provider_mode=fake`，不得写入真实质量达标报告。

## 时序评审结论

- 上传登记失败：有可重试清理和 dead 终态。
- AI 删除失败：知识库保持 deleting，有持久化重试，不提前删成员。
- 重复重建：返回已有任务，数据库约束防双写。
- Worker 重启：租约接管且幂等写入。
- 评测重启：运行、配置和进度持久化，可恢复或明确失败。
- 所有场景均不依赖内存补偿任务。
