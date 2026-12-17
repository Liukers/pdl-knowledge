# 配置与数据库初始化基线

本文说明数据库初始化基线。MySQL 只由 Go 管理，PostgreSQL 只由 Python/Alembic 管理；两侧不跨库执行 migration。

## 配置来源

1. 执行 `deploy/scripts/init-dev-env.sh` 生成权限为 600 的 `deploy/.env`。脚本只生成随机本地开发凭据，已有文件不会被覆盖。
2. 首次准备 Go 本地运行配置时，执行 `cp api/setting.example.yaml api/setting.yaml`。该文件被 Git 忽略。
3. Go 启动和 migration 必须设置 `PDL_MYSQL_DSN`、`PDL_SERVICE_TOKEN`、`PDL_JWT_SECRET`。DSN 是实际 MySQL 连接配置，JWT 环境值覆盖 `setting.yaml` 中的占位密钥。`PDL_AI_INTERNAL_URL` 默认为 `http://127.0.0.1:18000`，用于 Go 调用 AI 内网接口。
4. AI 配置必须设置 `PDL_SERVICE_TOKEN`、`PDL_PG_DSN`、`PDL_MINIO_ENDPOINT`、`PDL_MINIO_ACCESS_KEY`、`PDL_MINIO_SECRET_KEY`、`PDL_MINIO_BUCKET`。
5. 普通单元测试无需配置 Chat/Embedding；真实问答、索引、公开评测和安全套件需要对应 Provider。`deploy/providers.yaml` 只保存环境变量名。首版 `PDL_EMBEDDING_DIMENSIONS=1024`。
6. 配置错误只报告变量名，不输出 DSN、密码、API Key、服务令牌或 JWT 密钥。不要把真实 `.env` 或 `setting.yaml` 复制到文档和报告中。

## 启动基础服务

```bash
cd pdl-knowledge
docker compose -p pdl-knowledge --env-file deploy/.env -f deploy/docker-compose.yml up -d
```

等待 MySQL、PostgreSQL、MinIO 为 healthy。MinIO 初始化服务应退出码为 0。

## Go / MySQL 初始 migration

基线标识：`m0_03_initial`。使用脚手架内置 GORM AutoMigrate，不额外引入第二套 migration 工具。

```bash
cd pdl-knowledge
set -a
. deploy/.env
set +a
cd api
go run main.go -db
```

`-db` 现在只加载配置、日志、校验器和数据库连接，然后直接执行 migration；不会提前启动 Casbin、黑名单检查或服务端启动兜底。黑名单表和旧表升级均为幂等，不通过忽略 MySQL 1060/1061 错误实现重复执行。

当前结果：18 张表，包括脚手架系统表、token 黑名单、Casbin 规则、`knowledge_base`、`kb_member`、`ai_provider_config`、`ai_audit_log` 和上传补偿任务表。知识库名称非空、成员 `(kb_id,user_id)` 唯一由数据库约束保证；Provider 表只保存环境变量名。

重复执行同一命令必须成功。`-reset-db` 会删除数据，不属于正常初始化或重复 migration 操作。

## Python / PostgreSQL 初始 migration

Python 锁定为 3.12，直接依赖见 `ai/pyproject.toml`，完整环境锁定见 `ai/requirements.lock`。

```bash
cd pdl-knowledge
set -a
. deploy/.env
set +a
cd ai
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/alembic upgrade head
.venv/bin/alembic current
```

Alembic 初始 migration 从 `20261202_0001` 到 `20261202_0005` 建立基础结构，后续 migration 增加反馈、评测、Worker 健康、原件元数据、用量和诊断记录。**当前 head 为 `20261205_0015`**。执行 head 后包括 AI 领域业务表、`internal_request` 和 `alembic_version`，以及：

- `vector` 扩展和 `document_chunk.embedding vector(1024)`。
- 文档版本 `(document_id,version)` 唯一约束。
- 分块 `(document_version_id,content_hash,chunk_index)` 幂等约束。
- 分块 `(kb_id,document_version_id)` 索引和余弦距离 HNSW 索引。
- 任务 `(status,lease_expires_at)`、消息 `(conversation_id,created_at)`、引用 `(message_id,ordinal)` 等基础索引。

重复执行 `alembic upgrade head` 应保持当前版本并成功退出。不要在 `alembic.ini`、命令行参数或日志中写入真实 DSN；连接只从 `PDL_PG_DSN` 读取。

## 配置检查

```bash
cd pdl-knowledge/ai
.venv/bin/python -m app.config
```

完整环境显示“配置加载成功”。缺少任一必需变量时必须非零退出并指出变量名。Go 在缺少必需 PDL 环境变量时同样会在连接数据库前退出。

## 验收

```bash
cd pdl-knowledge
tests/acceptance/database-migrations.sh
```

脚本创建带随机后缀的独立空库，分别执行两次 MySQL/PostgreSQL migration，验证表、约束、索引、缺失配置和日志脱敏，结束后删除临时库与临时配置。不会清空或重建 开发环境的 `pdl_knowledge` 主库。
