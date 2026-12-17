# 备份与恢复

## 备份

```bash
deploy/scripts/backup.sh
```

默认写入被 Git 忽略的 `backups/pdl-<UTC时间>-<随机ID>/`：

- `mysql.sql`：MySQL 8.4 `mysqldump --single-transaction`，不包含 CREATE DATABASE，便于恢复到空目标库。
- `postgresql.dump`：PostgreSQL 自定义格式 `pg_dump`，包含 pgvector、会话、引用、评测和向量空间。
- `minio/`：通过 `mc mirror` 复制私有 bucket 全部对象。
- `manifest.json`：文件和对象 SHA-256、Alembic 版本、active Embedding 模型/维度/generation、文档 current_version、分块和会话数量。

备份不包含在 Git 中，文件权限仅当前用户可读写。mc 容器使用当前 UID/GID，避免产生 root 所有的备份文件。

保留策略默认 14 天，可通过 `PDL_BACKUP_RETENTION_DAYS` 调整；只清理带 manifest 且超期的 `pdl-*` 目录。备份根目录可用 `PDL_BACKUP_ROOT` 修改。

## 恢复

目标必须是空 MySQL/PostgreSQL 数据库和已初始化的私有 MinIO bucket：

```bash
deploy/scripts/restore.sh backups/pdl-...
```

流程：

1. 校验 MySQL、PostgreSQL 和每个 MinIO 备份文件的 SHA-256。
2. 检查 MySQL/PostgreSQL public 业务表数量，任一非空立即拒绝，不执行写入。
3. 使用 `mysql`、`pg_restore --exit-on-error` 和 `mc mirror` 恢复。
4. 核对 Alembic、active 模型/维度/generation、所有文档 current_version、分块数和会话数。

可通过 `PDL_ENV_FILE`、`PDL_COMPOSE_FILE` 与 `PDL_COMPOSE_PROJECT` 指定目标环境和 Compose 文件。Compose 的容器名、卷名和网络名支持独立覆盖，避免与源项目冲突。使用导出环境变量时，必须确保目标端口/容器/卷/网络变量优先于源环境；切回源项目前取消这些覆盖。

生产 Compose 的 PostgreSQL 仅位于容器内网。设置 `PDL_BACKUP_USE_AI=1` 后，备份脚本把本次备份复制到 AI 容器的唯一 `/tmp/<备份ID>` 目录，在容器内连接 PostgreSQL 并生成 manifest，再将 manifest 复制回宿主机并清理容器临时目录。设置 `PDL_RESTORE_USE_AI=1` 后，恢复脚本启动目标 AI 容器并在容器内校验恢复结果。两种模式都不需要公开 PostgreSQL 端口；完整命令见 `docs/test-server-deployment.md`。

## 恢复后必做

- 执行真实登录、上传并等待 ready、问答和引用原文检查。
- 抽样比较向量 SHA-256，不能只比较行数。
- 检查 active space 与当前 Provider 配置一致；模型切换通过候选空间流程，不直接改旧向量。
- 将备份存到独立介质并定期执行空环境恢复；只有备份文件存在不等于可恢复。

## 验收

完整空环境恢复和向量一致性演练结果见 `docs/release.md`。实际恢复前仍应在独立空项目中验证，不要只检查备份文件是否存在。
