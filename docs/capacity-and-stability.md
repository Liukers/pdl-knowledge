# 容量预算与稳定性

## 默认有界资源

| 项目 | 默认值 | 满载行为 |
| --- | --- | --- |
| Go 上传并发 | 2，`PDL_UPLOAD_MAX_CONCURRENCY` | 新请求立即 429 `UPLOAD_BUSY`，客户端稍后重试 |
| 单文件 | 20MiB，请求体 21MiB | 超过即 400，不继续读取 |
| 单 Worker 摄取并发 | 1 | 其余 job 持久化排队，多 Worker 用数据库锁竞争 |
| 解析文本 | 2,000,000 字符 | 明确失败并提示拆分文档 |
| 单版本分块 | 4000 | 明确失败并提示拆分文档 |
| Embedding 单批 | 10 条且最多 8000 字符 | 超出自动拆批 |
| 批次节奏 | 0.25 秒 | 限制请求速率，429 使用指数退避/Retry-After |

上传单请求会同时持有请求体和文件内容，按约 64MiB 预算；默认 2 并发约 128MiB，不含 Go/MinIO 基础开销。单 Worker 预算以实测为准，不用 OOM 作为限流方式。

## 崩溃恢复

- queued/running 任务由 PostgreSQL 锁和 lease 竞争，Worker 停止后其他 Worker 可接管。
- 版本 ready、job 尚未 done 时，接管者执行幂等 finalize：恢复 current_version、状态和旧版本清理，不重新解析或生成向量。
- 最后一次尝试期间崩溃，任务进入 failed，不永久滞留 running。
- ready 文档的并发重建复用活动 job，避免重复有效分块。
- Worker 主循环依赖异常会退避，不直接退出。

## 实测

容量与稳定性验收使用真实 Go/AI/MySQL/PostgreSQL/MinIO、两个 Worker 和真实 Provider，结果见 `docs/release.md`。
