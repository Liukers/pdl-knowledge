# 健康检查与运维告警

## 端点

- `GET /healthz`：Go 进程存活，不检查依赖。
- `GET /internal/health/live`：AI 进程存活，不访问数据库、对象存储或模型。
- `GET /internal/health`：基础依赖探活，PostgreSQL/MinIO 异常返回 503。
- `GET /internal/health/ready`：完整就绪，PostgreSQL、MinIO、Worker 或磁盘异常返回 503。
- `GET /api/v1/knowledge/health`：Go 鉴权后调用 AI `/ready`；AI 域不可用返回 503。

完整报告包含 `checks`、`alerts`、`details` 和 request_id。任务失败可以返回 HTTP 200 + `status=degraded`，避免历史失败让监控页面本身不可用；核心依赖异常始终 503。

## Worker 心跳

`worker_heartbeat` 保存 worker_id、last_seen_at、current_job_id、version 和状态。空闲轮询、任务领取、续租、评测执行和任务完成都会更新心跳。

- 没有 running 心跳：`worker=missing`。
- 超过 `PDL_WORKER_HEARTBEAT_TIMEOUT_SECONDS`：`worker=stale`，完整就绪返回 503。
- 默认超时 15 秒，验收使用 3 秒。
- Worker 主循环捕获数据库异常并退避，不在 PostgreSQL 短暂停止时直接退出；恢复后自动续心跳。

## 磁盘与任务告警

- `PDL_HEALTH_DISK_PATH` 默认 `/`。
- `PDL_HEALTH_DISK_MIN_FREE_MB` 默认 256；低于阈值返回 503。
- 失败摄取、评测、cleanup_task 和备份进入 alerts，包含 category、object_id、request_id、job_id、worker_id。
- 备份脚本成功会解析旧 backup 告警，失败尽量写入 `operation_alert`。
- Provider 健康报告 `not_configured`、`placeholder`、`configured_unverified`、`available`、`unavailable`；只有真实请求成功才标记 `available`，健康检查本身不发起付费模型请求。

健康故障与恢复验收结果见 `docs/release.md`。
