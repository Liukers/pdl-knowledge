# 新开发者环境说明

## 工具与资源

- Linux/WSL2、Docker Engine ≥24、Compose v2 或兼容版本。
- Go 1.25.8、Node 22.20.0、Corepack/pnpm 10.32.1、Python 3.12.3、Git、curl、openssl。
- 当前 4C8G 开发机只运行 MySQL、PostgreSQL/pgvector、MinIO 三个长期基础容器。Go/AI 验收进程按需启动并立即关闭，不并行启动第二套数据库或本地模型。

Node 使用 nvm：

```bash
. "$HOME/.nvm/nvm.sh"
nvm use 22.20.0
corepack enable
```

Go 若安装在 `$HOME/go/bin`，非交互 shell 先执行 `export PATH="$HOME/go/bin:$PATH"`。

## 获取配置和依赖

在项目根目录：

```bash
deploy/scripts/init-dev-env.sh
cp api/setting.example.yaml api/setting.yaml
python3 -m venv ai/.venv
ai/.venv/bin/python -m pip install -r ai/requirements.lock
ai/.venv/bin/python -m pip install -e ai
cd web
corepack pnpm install --frozen-lockfile
```

`deploy/.env` 和 `api/setting.yaml` 都被 Git 忽略。已有 `.env` 不会被初始化脚本覆盖；不要提交或复制真实密钥到报告。普通单元测试不需要 Chat/Embedding API Key，真实问答、文档索引、公开评测和安全套件需要配置对应 Provider。

## 启动和初始化

```bash
cd pdl-knowledge
docker compose -p pdl-knowledge --env-file deploy/.env -f deploy/docker-compose.yml up -d
set -a
. deploy/.env
set +a
cd api
go run main.go -db
cd ../ai
.venv/bin/alembic upgrade head
```

开发端口：MySQL 13306、PostgreSQL 15432、MinIO API 19000、Console 19001，均只绑定 127.0.0.1。已有 mysql8/redis-dev/mqtt-dev 不属于 PDL，不要停止、删除或复用其数据卷。

按需运行服务：

```bash
cd ai
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000

# 另开终端运行摄取 Worker；SIGTERM/SIGINT 会请求优雅停止
.venv/bin/python -m app.worker

cd api
go run main.go  # setting.yaml 默认 8080；PDL_AI_INTERNAL_URL 默认 127.0.0.1:18000
```

本地脚手架初始管理员为 `admin/admin123`，只用于合成开发数据；任何非本机或共享环境必须先修改默认密码并关闭验证码测试旁路。登录后创建知识库、上传文档，即可使用当前版本的问答、引用和评测功能。

## 质量检查

```bash
scripts/quality.sh all
WITH_INTEGRATION=1 scripts/quality.sh all
```

第二条要求三个基础服务已启动，会执行真实 PostgreSQL/MinIO 集成，并调用数据库、Go↔AI 内网链路和业务契约集成测试。内部阶段聚合验收脚本不属于公开验收入口。

不要并行运行多个会操作同一开发库的验收脚本。测试产生的 Go/AI 进程、临时配置、数据库和构建产物由脚本清理。

## 文档顺序

1. `docs/scaffold-baseline.md`
2. `docs/database-baseline.md`
3. `docs/business-contract.md`
4. `docs/compensation-design.md`
5. `docs/quality.md`
6. `docs/release.md`

历史阶段验收摘要见 `docs/release.md`。所有功能变更仍须独立测试和验收，不通过删除测试、替换真实依赖或缩小范围取得通过。
