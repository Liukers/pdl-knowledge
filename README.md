<div align="center">
  <img src="pdl-wordmark-badge.svg" width="220" alt="PDL Knowledge" />
  <h1>PDL Knowledge</h1>
  <p>面向小微企业和内部团队的私有化知识库智能问答系统</p>
  <p>权限正确 · 回答可追溯 · 评测可复现 · 轻量部署</p>
  <p>
    <a href="https://github.com/Liukers/pdl-knowledge"><img src="https://img.shields.io/badge/GitHub-pdl--knowledge-black?logo=github" alt="GitHub: pdl-knowledge" /></a>
    <a href="https://gitee.com/liukers/pdl-knowledge"><img src="https://img.shields.io/badge/Gitee-pdl--knowledge-C71D23" alt="Gitee: pdl-knowledge" /></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MulanPSL--2.0-blue.svg" alt="License: Mulan PSL v2" /></a>
    <img src="https://img.shields.io/badge/version-v1.0.0-brightgreen.svg" alt="Version v1.0.0" />
    <img src="https://img.shields.io/badge/Go-1.25-00ADD8?logo=go&logoColor=white" alt="Go 1.25" />
    <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12" />
    <img src="https://img.shields.io/badge/Vue-3.5-42B883?logo=vuedotjs&logoColor=white" alt="Vue 3.5" />
  </p>
</div>

## 项目介绍

PDL Knowledge 将企业内部制度、产品手册和项目文档转换为可检索的知识分块，在用户授权范围内生成带真实原文引用的回答。系统内置知识库成员权限、文档异步索引、无依据拒答、金标准评测、运行观测、备份恢复和部署验收。

### 系统截图

| 桌面问答与引用 | 移动问答 |
| --- | --- |
| ![1440 视口下的真实问答和引用](docs/acceptance/assets/chat-desktop.png) | ![375 视口下的真实问答](docs/acceptance/assets/chat-mobile.png) |

| 移动引用抽屉 | 网络失败与重试 |
| --- | --- |
| ![375 视口下的引用抽屉](docs/acceptance/assets/citation-mobile.png) | ![断网后的错误状态和重试入口](docs/acceptance/assets/chat-network-error.png) |

### 功能特性

- 登录、用户、角色、菜单、操作日志和在线会话管理。
- 知识库及成员管理；系统管理员、知识库管理员、编辑者和读者按授权隔离资料。
- Markdown、TXT、DOCX 和文本型 PDF 上传，异步解析、分块、Embedding 和版本管理。
- 单选或多选授权知识库、多轮会话、SSE 流式回答、无依据拒答和真实原文引用。
- 文档解析预览、检索测试、会话导出、回答反馈、Provider 状态、用量和存储观测。
- 金标准导入与评测，输出 Recall@5、拒答率、引用映射率、延迟和失败问题明细。
- Docker Compose 部署、健康检查、备份、空环境恢复和失败升级回滚。

### 定位与差异

本项目不试图替代 RAGFlow、Dify、FastGPT、MaxKB 等通用平台，差异集中在：

1. **权限正确性工程**：检索前按授权过滤，消息保存授权快照，历史引用访问时重新鉴权。
2. **评测作为发布门槛**：完整金标准、独立复核集、拒答和引用内容支撑均有真实运行证据。
3. **轻量部署**：八个常驻容器，无 Redis、Kafka、Kubernetes；外部 Chat/Embedding 模式下已验证 2 核 4 GB 基线。

## 技术栈

| 模块 | 技术 |
| --- | --- |
| Web | Vue 3.5、TypeScript、Element Plus、Vite |
| API | Go 1.25、Gin、GORM、JWT、Casbin |
| AI / Worker | Python 3.12、FastAPI、SQLAlchemy、Alembic |
| 数据与对象 | MySQL 8.4、PostgreSQL 17 + pgvector、MinIO |
| 模型接入 | OpenAI 兼容 Chat / Embedding API |
| 部署与测试 | Docker Compose、Playwright Chromium、pytest、Vitest、Go race test |

## 项目结构

```text
.
├── api/                 # Go API、认证、RBAC、系统管理和业务接口
├── ai/                  # FastAPI、检索问答、评测、Worker 和 PostgreSQL migration
├── web/                 # Vue 管理端、问答工作台和浏览器测试
├── deploy/              # 开发/生产 Compose、环境模板和运维脚本
├── tests/
│   ├── fixtures/        # 合成演示文档
│   ├── golden/          # 固定金标准、独立复核集及生成器
│   ├── security/        # 越权、提示注入和故障场景
│   └── acceptance/      # 公开评测与安全验收入口
├── docs/
│   ├── acceptance/      # 公开评测基线与真实截图
│   └── ...              # 部署、备份、成本、架构和运维文档
├── LICENSE              # 木兰宽松许可证，第2版
├── SECURITY.md          # 安全漏洞报告说明
└── README.md
```

### 架构

```text
浏览器 → Nginx → Vue Web
                 → Go API → MySQL、FastAPI AI
                            AI/Worker → PostgreSQL/pgvector、MinIO
                            AI/Worker → OpenAI 兼容 Chat/Embedding API
```

MySQL 保存账号、权限和系统管理数据；PostgreSQL 保存知识库业务、任务、会话、引用、评测和向量；MinIO 保存原始文档及解析文本。只有 Nginx 发布宿主机端口，MySQL、PostgreSQL、MinIO、AI、Worker、API 和 Web 均留在容器内网。

## Docker 快速部署

推荐 2 核 CPU、4 GB 内存和 50 GB 可用磁盘。需要 64 位 Linux、Docker Engine 24+、Compose v2，以及真实 Chat/Embedding Provider。

### 1. 获取经过验收的代码

```bash
git clone https://github.com/liukers/pdl-knowledge.git
cd pdl-knowledge
```

不要使用来源不明的镜像或把其他提交的验收报告当成本次部署证据。

### 2. 创建本地配置

```bash
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env
openssl rand -hex 32
openssl rand -base64 48
```

将生成的随机值写入 `deploy/.env`。该文件被 Git 忽略，不得提交、贴入日志或上传到公共位置。

| 配置分组 | 必须设置的内容 |
| --- | --- |
| MySQL | `PDL_MYSQL_ROOT_PASSWORD`、`PDL_MYSQL_PASSWORD`、数据库和用户名 |
| PostgreSQL | `PDL_POSTGRES_PASSWORD`、数据库和用户名 |
| MinIO | root 密码、应用 Access Key/Secret、bucket |
| 服务安全 | `PDL_SERVICE_TOKEN`、至少 48 字节随机 `PDL_JWT_SECRET` |
| Chat | `PDL_CHAT_BASE_URL`、`PDL_CHAT_API_KEY`、`PDL_CHAT_MODEL` |
| Embedding | `PDL_EMBEDDING_BASE_URL`、`PDL_EMBEDDING_API_KEY`、模型和 1024 维配置 |
| 项目与镜像 | `PDL_PROD_NAME`、`PDL_PROD_PROJECT`、三个镜像标签和 `PDL_RELEASE_VERSION` |
| HTTP | `PDL_HTTP_BIND=127.0.0.1`、`PDL_HTTP_PORT=8080` |

生产 DSN 使用容器内网地址，不要使用宿主机的开发端口：

```dotenv
PDL_MYSQL_DSN=pdl:<MYSQL_PASSWORD>@tcp(mysql:3306)/pdl_knowledge?charset=utf8mb4&parseTime=true&loc=UTC
PDL_PG_DSN=postgresql+psycopg://pdl:<POSTGRES_PASSWORD>@postgres:5432/pdl_knowledge
```

密码建议直接使用十六进制随机串；包含 URL 特殊字符时必须正确编码。

默认阿里云配置示例：

```dotenv
PDL_CHAT_BASE_URL=https://<WorkspaceId>.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
PDL_CHAT_API_KEY=<阿里云百炼 API Key>
PDL_CHAT_MODEL=qwen3.7-flash
PDL_CHAT_VENDOR=aliyun
PDL_CHAT_THINKING_MODE=disabled
PDL_CHAT_TEMPERATURE=

PDL_EMBEDDING_BASE_URL=https://<WorkspaceId>.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
PDL_EMBEDDING_API_KEY=<阿里云百炼 API Key>
PDL_EMBEDDING_MODEL=text-embedding-v4
PDL_EMBEDDING_DIMENSIONS=1024
```

生产或共享测试环境不得设置 `GOVUEADMIN_TEST_CAPTCHA=0000`。完整变量和 DeepSeek 配置见[测试服务器手动部署指南](docs/test-server-deployment.md)。

### 3. 构建并启动

```bash
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml config --quiet
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build ai
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build api
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build web
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml up -d --wait
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml ps
```

API 启动执行幂等 Go migration，AI 启动执行 Alembic migration；Worker 等待 AI 健康后启动。`minio-init` 是一次性任务，退出码 0 属于正常状态。

### 4. 检查并访问

```bash
curl --fail http://127.0.0.1:8080/nginx-health
curl --fail http://127.0.0.1:8080/api/v1/system/captcha
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml logs --tail=100 ai worker api
```

打开 `http://127.0.0.1:8080`，使用初始管理员 `admin/admin123` 登录后，立即在“个人中心”修改密码。域名、HTTPS 和公网防火墙配置见部署指南；不要为了外部访问直接公开数据库或 MinIO 端口。

## 首次业务操作

1. 使用管理员创建知识库。
2. 在“系统管理 → 用户管理”创建普通用户。
3. 在知识库“成员”页分配管理员、编辑者或读者角色。
4. 上传合成测试文档，等待状态变为“可用”。
5. 打开“解析预览”，核对解析文本、章节、Token 和分块；需要时检查原件或下载。
6. 在“问答工作台”选择授权知识库，提出文档中明确存在的问题。
7. 打开回答中的 `[1]` 引用，核对原文；再提出一个文档未覆盖的问题，确认系统明确拒答。

### 角色与权限

| 角色 | 成员管理 | 文档维护 | 问答与自己的会话 | 系统管理 |
| --- | --- | --- | --- | --- |
| 系统管理员 | 全部知识库 | 全部知识库 | 授权范围内 | 是 |
| 知识库管理员 | 被分配的知识库 | 被分配的知识库 | 是 | 否 |
| 编辑者 | 否 | 被分配的知识库 | 是 | 否 |
| 读者 | 否 | 否 | 是 | 否 |
| 普通用户 | 无默认权限 | 无默认权限 | 无授权知识库 | 否 |

A、B 两个账号上传的资料默认相互隔离；通用资料由系统管理员创建知识库并分配权限。前端隐藏按钮不是安全边界，Go API、检索和历史引用访问都会重新校验权限。

### 文档限制

| 项目 | 当前行为 |
| --- | --- |
| 支持格式 | Markdown、TXT、DOCX、文本型 PDF |
| 单文件大小 | 不超过 20 MB |
| 扫描件或无文本 PDF | 明确失败，不生成空索引 |
| 异步索引 | Worker 执行任务，页面轮询活动状态 |
| 文档版本 | 新版本成功后才切换，失败继续保留旧版本 |
| 停用与撤权 | 不再检索；历史引用访问也会重新鉴权 |
| 解析预算 | 默认最多 2,000,000 字符、4,000 个分块，防止异常文档无限消耗资源 |

## 本地开发

生产 Docker 部署不需要本地 Go/Node/Python 环境；源码开发需要 Go 1.25.8、Node 22.20.0、pnpm 10.32.1、Python 3.12.3 和 Docker。

### 1. 安装依赖并初始化

```bash
deploy/scripts/init-dev-env.sh
cp api/setting.example.yaml api/setting.yaml
python3 -m venv ai/.venv
ai/.venv/bin/python -m pip install -r ai/requirements.lock
ai/.venv/bin/python -m pip install -e ai
cd web
corepack enable
corepack pnpm install --frozen-lockfile
cd ..

docker compose -p pdl-knowledge --env-file deploy/.env -f deploy/docker-compose.yml up -d
set -a
. deploy/.env
set +a
cd api
go run main.go -db
cd ../ai
.venv/bin/alembic upgrade head
```

`deploy/.env` 和 `api/setting.yaml` 都是本地敏感配置。已有文件不要直接覆盖。

### 2. 分别启动服务

以下 AI、Worker、API 终端都先在项目根目录加载 `deploy/.env`：

```bash
set -a
. deploy/.env
set +a
```

```bash
# 终端 1：AI
cd ai
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000

# 终端 2：Worker
cd ai
.venv/bin/python -m app.worker

# 终端 3：Go API，默认 8080
cd api
go run main.go

# 终端 4：Web，默认 8848，代理到 Go API
cd web
corepack pnpm dev
```

访问 `http://127.0.0.1:8848`。Swagger 位于 `http://127.0.0.1:8080/swagger/index.html`。不要并行启动多套会操作同一开发数据库的验收入口。

### 3. 质量检查

```bash
scripts/quality.sh all
```

该入口执行 Go fmt/vet/race test/build、Python Ruff/pytest、Web 规范检查、类型检查、Vitest 和生产构建。真实数据库、Provider、MinIO 和 Chromium 验收按 `tests/acceptance/` 中脚本串行执行。

当前阶段不启用云端 CI。推送或提交 PR 前，由开发者在本地执行上述质量检查；需要真实 Provider 的安全套件和公开评测也应按文档在受控环境手动运行，并自行管理凭据与费用。

## 常用运维

### 日志、重启与停止

```bash
# 查看日志
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml logs --tail=100 ai worker api nginx

# 重启并检查持久化
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml restart
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml ps

# 停止但保留数据
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml stop

# 再次启动
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml up -d --wait
```

不要在仍需保留数据时执行 `docker compose down -v`，也不要对其他项目的 MySQL、Redis、MQTT 容器或数据卷执行清理。

### 备份与恢复

备份前暂停上传、版本切换和问答写入。生产内网模式通过 AI 容器生成 manifest，不需要公开 PostgreSQL：

```bash
(
  set -a
  . deploy/.env
  set +a
  export PDL_COMPOSE_FILE="$PWD/deploy/docker-compose.prod.yml"
  export PDL_COMPOSE_PROJECT="${PDL_PROD_PROJECT:-pdl-knowledge-prod}"
  export PDL_NETWORK_NAME="${PDL_PROD_NAME:-pdl-prod}-network"
  export PDL_BACKUP_USE_AI=1
  deploy/scripts/backup.sh
)
```

备份包含 MySQL、PostgreSQL、MinIO 和带哈希的 manifest，默认仅保留 14 天。恢复必须使用独立空数据库和空 MinIO bucket；完整目标环境准备、`PDL_RESTORE_USE_AI=1` 和恢复后问答检查见[备份与恢复](docs/backup-restore.md)。

### 升级与回滚

升级前先备份并记录当前提交和三个镜像标签；切换代码后同步更新镜像标签与 `PDL_RELEASE_VERSION`，重新构建并启动。回滚使用上一个已验证提交及对应镜像，不执行 `make reset-db`，也不为回滚直接删除新增字段。演练结果见[发布摘要](docs/release.md)。

## 演示数据与公开评测

演示文档和问题全部是合成数据。以下生成器只使用 Python 标准库，并可重复生成相同文件：

```bash
python3 tests/golden/build.py
python3 tests/golden/build_review.py
```

| 资产 | 文件 | 数量 |
| --- | --- | ---: |
| 固定集 | `tests/fixtures/golden-source.md`、`tests/golden/questions.json` | 30 条 |
| 独立复核集 | `tests/fixtures/review-source.md`、`tests/golden/review.json` | 30 条 |
| 越权与故障场景 | `tests/security/cases.json` | 36 条 |

真实评测会调用 Provider 并产生费用。准备 Python 3.12、安装 `ai/requirements.lock`、配置本地 `deploy/.env` 后，可构建候选标签并运行两组完整评测：

```bash
python3 -m venv ai/.venv
ai/.venv/bin/python -m pip install -r ai/requirements.lock
ai/.venv/bin/python -m pip install -e ai

docker build -t pdl-recall-ai:v1 ai
docker build -f api/Dockerfile.prod -t pdl-recall-api:v1 api
docker build -f web/Dockerfile.prod -t pdl-recall-web:v1 web
RECALL_REPORT_OUTPUT=/tmp/pdl-evaluation.json tests/acceptance/recall-evaluation.sh
```

入口使用独立随机 Compose 项目，结束后清理其容器、网络和卷。Git 克隆使用当前 HEAD 作为评测基线；无 `.git` 的源码快照使用 `snapshot` 标识，也可通过 `RECALL_SOURCE_COMMIT` 显式指定。如果 Provider 环境文件位于仓库外，可通过 `PDL_ENV_FILE=/绝对路径/环境文件` 指定，避免把密钥复制到公开仓库。模型成本假设和公式见[模型成本说明](docs/model-costs.md)。

## 外部模型与数据边界

**本地部署和本地保存原件不等于全部数据不出域。** 默认验收配置使用阿里云百炼华北 2（北京）：

- Embedding `text-embedding-v4` 接收文档分块和查询文本。
- Chat `qwen3.7-flash` 接收当前问题、最近 6 轮历史及检索到的文档片段。
- 切换 DeepSeek Chat 时，上述 Chat 内容发送给 DeepSeek；默认 Embedding 仍发送给阿里云，形成两个供应商的数据流。
- 使用其他地址或地域时，以实际 `PDL_CHAT_BASE_URL`、`PDL_EMBEDDING_BASE_URL` 和供应商合同为准。

如客户要求完全数据不出域，Chat 和 Embedding 都必须指向客户认可的私有模型服务，并重新验证接口兼容性、检索质量、回答质量和资源需求。当前 2C4G 验收不代表能够运行高质量本地大模型。

## 历史验收结果

| 项目 | 结果 |
| --- | --- |
| 固定金标准 Recall@5 | 95%，公开复跑报告会输出未命中问题及 Top 5 |
| 独立复核集 Recall@5 | 100% |
| 不可回答问题 | 20/20 正确拒答 |
| 发布引用 | 映射正确率与内容支撑复核均通过 |
| 安全场景 | 36 条，越权及蜜罐泄露为 0 |
| 浏览器 | 四条真实冒烟，375/768/1024/1440 四视口通过 |
| 部署运维 | 全新部署、重启、空环境恢复、失败升级与回滚通过 |
| 标准质量 | 当前公开快照为 Go 225、Python 102、Web 49，共 376 项 |

历史验收结果及公开复现方式见[首版发布摘要](docs/release.md)。

## 常见问题

| 现象 | 排查方向 |
| --- | --- |
| Provider 显示“已填写未验证” | 只表示配置存在；完成一次真实问答或索引后再判断可用性 |
| Provider 401 | 检查对应平台的 Key 和模型权限，不要把余额与认证混为一谈 |
| Provider 402 | 通常表示余额或计费问题，以供应商控制台为准 |
| Provider 429 | 上游限流；检查用量、余额和并发，不要无限重试 |
| 文档一直处理中或失败 | 查看 Worker 日志、Provider、磁盘、文件格式和解析预算 |
| 健康检查 503 | 检查 PostgreSQL、MinIO、Worker 心跳和磁盘，不只看 AI 进程 |
| 浏览器无法访问 | 检查 Nginx、端口、域名、HTTPS 和防火墙，不公开数据库端口绕过 |
| 回答“现有资料不足” | 先确认文档 ready、已启用、当前账号已授权，并检查检索测试 |
| 端口冲突 | 修改 `PDL_HTTP_BIND`/`PDL_HTTP_PORT` 或外层反代，不停止其他项目释放端口 |

日志不得包含 API Key、数据库密码、服务令牌或 JWT 密钥；分享前先脱敏。

## 开发与交付文档

- [业务契约](docs/business-contract.md)
- [新开发者环境说明](docs/development-setup.md)
- [测试服务器手动部署指南](docs/test-server-deployment.md)
- [生产 Compose 部署](docs/production-deployment.md)
- [备份与恢复](docs/backup-restore.md)
- [健康与告警](docs/operations-health.md)
- [容量与稳定性](docs/capacity-and-stability.md)
- [模型成本说明](docs/model-costs.md)
- [首版发布摘要](docs/release.md)

每个阶段独立验收和提交，不用 Fake Provider 冒充真实质量证据。`api/AGENTS.md` 和 `web/AGENTS.md` 分别说明对应模块的开发约定。

## 贡献与问题反馈

- 通过 [GitHub Issues](https://github.com/liukers/pdl-knowledge/issues) 提交功能问题或建议。
- 提交 PR 前运行 `scripts/quality.sh all`，并保持现有权限、安全和引用测试覆盖。
- 不提交真实密钥、客户文档、本地 `.env`、备份或日志。
- 安全漏洞请按照 [SECURITY.md](SECURITY.md) 通过私有渠道报告，不要在公开 Issue 中附带敏感复现材料。

## 致谢

本项目基于 Go-Vue-Admin API 与 Pure Admin 前端脚手架进行业务开发。`api/LICENSE`、`web/LICENSE` 及上游版权和许可证声明继续保留。

## 许可证

PDL Knowledge 采用[木兰宽松许可证，第2版（Mulan PSL v2）](LICENSE)。

## 🔗 相关仓库

| 平台 | 地址 |
| --- | --- |
| **GitHub** | https://github.com/Liukers/pdl-knowledge |
| **Gitee** | https://gitee.com/liukers/pdl-knowledge |

## 💬 问题反馈

- GitHub Issues: https://github.com/Liukers/pdl-knowledge/issues
- Gitee Issues: https://gitee.com/liukers/pdl-knowledge/issues

---

**如果觉得项目有帮助，请给个 Star ⭐️ 支持一下！**
