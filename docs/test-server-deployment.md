# PDL Knowledge 测试服务器手动部署指南

本文用于将当前代码部署到独立 Linux 测试服务器进行人工测试。当前已完成全部阶段验收和最终发布评审，首版具备正式发布条件；本文仍不承诺对外 SaaS 服务能力。

推荐基线：首版发布评审通过后的公开快照。发布摘要见 `docs/release.md`。部署其他提交时，应同步替换下文版本号和镜像标签，并重新核对对应验收证据。

## 1. 服务器与网络要求

- 推荐 2 核 CPU、4 GB 内存、50 GB 可用磁盘；八容器 CPU 限额合计 2 核、内存限额合计 3200 MiB。
- 64 位 Linux、Docker Engine 24+ 和 Compose v2 插件。
- 可访问 Docker 镜像仓库、Git 仓库和实际使用的 Chat/Embedding Provider。
- 一个解析到测试服务器 IP 的域名，例如 `kb-test.example.com`。
- 防火墙仅开放 SSH、80、443。MySQL、PostgreSQL、MinIO、AI、Worker、API 和 Web 不发布宿主机端口。

先检查：

```bash
docker version
docker compose version
df -h
free -h
```

如果服务器还运行其他 MySQL、Redis、MQTT 或业务系统，不要停止、删除或修改它们，也不要复用其数据卷。

## 2. 获取指定版本代码

在服务器上创建目录并获取代码：

```bash
sudo mkdir -p /opt/pdl-knowledge
sudo chown -R "$USER":"$USER" /opt/pdl-knowledge
cd /opt/pdl-knowledge
```

使用 Git 时：

```bash
git clone https://github.com/liukers/pdl-knowledge.git .
git checkout main
# 如需固定到正式发布版本，也可改用对应 Tag 或完整提交哈希
git status --short --branch
```

也可以使用安全文件传输工具上传整个仓库。不要上传本机 `deploy/.env`、`api/setting.yaml`、备份、日志、`node_modules` 或构建产物。生产镜像只使用 `deploy/.env`，不需要创建 `api/setting.yaml`。

## 3. 创建本地环境文件

```bash
cd /opt/pdl-knowledge
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env
```

生成足够的随机值并写入 `deploy/.env`。建议密码使用十六进制随机串，避免 DSN 转义问题：

```bash
openssl rand -hex 32
openssl rand -base64 48
```

逐项设置下表。`<...>` 是必须替换的占位符，不要原样保留。示例文件未列出的生产专用变量请直接追加，不要修改其他既有配置。

| 配置项 | 建议值 |
| --- | --- |
| `PDL_MYSQL_ROOT_PASSWORD` | `<MySQL root 随机密码>` |
| `PDL_MYSQL_DATABASE` | `pdl_knowledge` |
| `PDL_MYSQL_USER` | `pdl` |
| `PDL_MYSQL_PASSWORD` | `<pdl 用户随机密码>` |
| `PDL_POSTGRES_DATABASE` | `pdl_knowledge` |
| `PDL_POSTGRES_USER` | `pdl` |
| `PDL_POSTGRES_PASSWORD` | `<PostgreSQL 随机密码>` |
| `PDL_MINIO_ROOT_USER` | `pdl_admin` |
| `PDL_MINIO_ROOT_PASSWORD` | `<MinIO root 随机密码>` |
| `PDL_MINIO_ACCESS_KEY` | `pdl_app` |
| `PDL_MINIO_SECRET_KEY` | `<MinIO 应用随机密钥>` |
| `PDL_MINIO_BUCKET` | `pdl-knowledge` |
| `PDL_SERVICE_TOKEN` | `<至少 32 字符随机值>` |
| `PDL_JWT_SECRET` | `<至少 48 字节随机值>` |
| `PDL_PROD_NAME` | `pdl-test` |
| `PDL_PROD_PROJECT` | `pdl-test` |
| `PDL_API_IMAGE` | `pdl-test-api:v1` |
| `PDL_AI_IMAGE` | `pdl-test-ai:v1` |
| `PDL_WEB_IMAGE` | `pdl-test-web:v1` |
| `PDL_RELEASE_VERSION` | `v1` |
| `PDL_HTTP_BIND` | `127.0.0.1` |
| `PDL_HTTP_PORT` | `8080` |
| `GOVUEADMIN_TEST_CAPTCHA` | 留空，禁止设置 `0000` |

DSN 按实际密码填写：

```dotenv
PDL_MYSQL_DSN=pdl:<MYSQL_PASSWORD>@tcp(mysql:3306)/pdl_knowledge?charset=utf8mb4&parseTime=true&loc=UTC
PDL_PG_DSN=postgresql+psycopg://pdl:<POSTGRES_PASSWORD>@postgres:5432/pdl_knowledge
```

如果密码包含 URL 特殊字符，应先做 URL 编码；直接使用 `openssl rand -hex` 生成的密码更简单。

## 4. 配置真实 Provider

### 阿里云 Chat + Embedding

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

### 或 DeepSeek Chat + 阿里云 Embedding

```dotenv
PDL_CHAT_BASE_URL=https://api.deepseek.com
PDL_CHAT_API_KEY=<DeepSeek API Key>
PDL_CHAT_MODEL=deepseek-flash
PDL_CHAT_VENDOR=deepseek
PDL_CHAT_THINKING_MODE=disabled
PDL_CHAT_TEMPERATURE=
```

`PDL_DEEPSEEK_API_KEY` 仅用于显式第二 Provider 验收，不改变当前 Provider。当前运行配置由上述 `PDL_CHAT_*` 决定。不要同时把不同厂商的地址、模型和 Key 混用。

保留 Compose 中的默认检索阈值，除非有独立评测依据。Embedding 固定 `text-embedding-v4` 和 1024 维；更换模型或维度必须走全量重建流程，不能只改环境变量。

## 5. 构建并启动

在项目根目录依次执行：

```bash
cd /opt/pdl-knowledge
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml config --quiet
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build ai
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build api
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build web
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml up -d
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml ps
```

应有 MySQL、PostgreSQL、MinIO、AI、Worker、API、Web、Nginx 八个常驻容器；`minio-init` 是一次性任务，退出属于正常行为。API 启动会执行 Go migration，AI 启动会执行 Alembic migration。

基础检查：

```bash
curl --fail http://127.0.0.1:8080/nginx-health
curl --fail http://127.0.0.1:8080/api/v1/system/captcha
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml logs --tail=100 ai worker api
```

日志不得包含 API Key、数据库密码、服务令牌或 JWT 密钥。出现密钥时先停止分享日志并排查，不要把原始日志贴到公共渠道。

## 6. 配置域名和 HTTPS

Compose 的 Nginx 已绑定 `127.0.0.1:8080`，下一步用宿主机 HTTPS 反向代理转发到该端口。不要同时把 `PDL_HTTP_BIND` 改成 `0.0.0.0`，除非明确只在受控内网使用 HTTP。

以下以 Caddy 为例。安装 Caddy 后设置 `/etc/caddy/Caddyfile`：

```caddy
kb-test.example.com {
    reverse_proxy 127.0.0.1:8080 {
        flush_interval -1
    }
}
```

然后执行：

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
curl --fail https://kb-test.example.com/nginx-health
```

`flush_interval -1` 用于流式问答；不要再为该链路启用响应缓冲或 gzip。80 端口只用于 HTTP 到 HTTPS 跳转和证书签发。

## 7. 首次登录和人工测试

访问 `https://kb-test.example.com`，使用初始管理员 `admin/admin123` 登录后，**立即在“个人中心”修改密码**。不要启用验证码测试旁路，不要继续把默认账号交给其他测试人员。

按顺序完成：

1. 创建独立测试知识库和测试用户，分配管理员、编辑者、读者角色。
2. 上传小型合成 MD、TXT、DOCX 和文本型 PDF，等待状态变为“可用”；扫描 PDF 应明确失败，不产生空索引。
3. 在文档“解析预览”中核对纯文本、章节、Token、字符数和分块；检查“原文”预览与下载。
4. 提出文档中明确存在的问题，确认流式回答和真实引用；打开引用原文。
5. 提出文档未覆盖的问题，确认 `no_evidence` 且没有虚构引用。
6. 编辑者运行“检索测试”，检查候选、阈值和入选状态；读者不应有该入口。
7. 上传文档新版本，确认成功切换、失败时旧版本继续服务、历史引用不丢失。
8. 停用文档后确认不再检索，重新启用后恢复。
9. 对读者撤权，确认无法读取知识库、解析文本、分块或历史引用。
10. 在“系统设置 → 模型状态”检查 Provider：占位或未配置不能显示可用；只有真实请求成功才显示“真实请求可用”。
11. 导入合成金标准并运行评测，检查报告、JSON 和 Markdown 导出。
12. 重启 Compose，确认文档、会话和引用仍在。

```bash
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml restart
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml ps
```

所有测试数据应与真实客户资料隔离。使用云端 Provider 时，当前问题、历史消息、检索片段和文档分块会发送给供应商；本地保存原件不等于全部数据不出域。

## 8. 备份与恢复

生产配置使用 `postgres:5432` 容器内网地址。以下命令通过同项目 AI 容器生成或校验 manifest，不要求宿主机连接 PostgreSQL，也不要公开数据库或 MinIO 端口。部署与恢复验收已在真实 MySQL、PostgreSQL、MinIO 和 Provider 环境完成备份及空环境恢复演练。

备份前暂停上传、版本切换和问答等写入。确保源项目 AI 容器健康，然后在项目根目录执行：

```bash
cd /opt/pdl-knowledge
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

备份写入 `backups/pdl-<UTC时间>-<随机ID>/`，包含 MySQL、PostgreSQL、MinIO 和 manifest。目录权限仅当前用户可访问，默认保留 14 天；不要提交 Git 或上传到公共对象存储。生产环境应再复制到独立安全介质。

恢复必须使用独立空 MySQL/PostgreSQL 卷和已初始化的空 MinIO bucket。为目标环境准备独立 env 文件、项目名、容器名、卷名、网络名和端口，先只启动基础服务：

```bash
cd /opt/pdl-knowledge
TARGET_ENV=<目标环境 env 文件的绝对路径>
docker compose --env-file "$TARGET_ENV" -f deploy/docker-compose.prod.yml up -d --wait mysql postgres minio minio-init
(
  set -a
  . "$TARGET_ENV"
  set +a
  export PDL_ENV_FILE="$TARGET_ENV"
  export PDL_COMPOSE_FILE="$PWD/deploy/docker-compose.prod.yml"
  export PDL_COMPOSE_PROJECT="${PDL_PROD_PROJECT:-pdl-knowledge-prod}"
  export PDL_NETWORK_NAME="${PDL_PROD_NAME:-pdl-prod}-network"
  export PDL_RESTORE_USE_AI=1
  deploy/scripts/restore.sh <备份目录的绝对路径>
)
docker compose --env-file "$TARGET_ENV" -f deploy/docker-compose.prod.yml up -d --wait
```

恢复脚本先校验全部备份文件 SHA-256，任一数据库非空即在写入前拒绝；恢复后核对 Alembic、Embedding 模型/维度/向量空间代次、全部文档 `current_version`、分块数和会话数。完成后必须实际登录，核对历史会话、引用和原件，再执行一次真实问答。不要用复制运行中数据卷代替一致性备份。

默认开发路径、保留策略和 manifest 字段见 `docs/backup-restore.md`；发布摘要见 `docs/release.md`。

## 9. 升级与回滚

升级前先备份并记录当前镜像标签。拉取新提交后：

```bash
cd /opt/pdl-knowledge
git fetch --all --tags
git checkout <新的完整提交哈希>
```

同步更新 `deploy/.env` 中三个镜像标签和 `PDL_RELEASE_VERSION`，然后重新构建并执行：

```bash
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build ai
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build api
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build web
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml up -d
```

回滚时先备份，再切回上一个已验证提交和对应镜像标签，重新构建并 `up -d`。migration 默认向后兼容，不要为了回滚直接删除新字段或执行 `make reset-db`、`-reset-db`。

停止服务保留数据：

```bash
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml stop
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml up -d
```

**不要在测试数据仍需保留时执行 `docker compose down -v`。**

## 10. 常见问题

- **Provider 显示未验证**：表示配置已填写但尚未完成真实请求，不代表可用，也不是凭证错误。完成一次真实问答或索引后再判断。
- **401**：Provider 认证失败，检查对应平台的 Key，不要把余额与认证混为一谈；余额不足在 DeepSeek 中通常是 402。
- **429**：上游限流，Worker 会按既有上限重试；持续失败时检查用量、并发和余额，不要无限重试。
- **文档一直处理中**：检查 Worker 日志、Provider 状态和磁盘；扫描件、无文本 PDF 和超过解析预算的文档会明确失败。
- **健康检查 503**：检查 PostgreSQL、MinIO、Worker 心跳和磁盘，不要只看 AI 进程存活。
- **浏览器无法访问**：检查域名 DNS、HTTPS、80/443 防火墙和 Caddy，Compose 的 8080 只应监听回环地址。
- **端口冲突**：不要停止其他项目来“释放端口”；修改 `PDL_HTTP_BIND`/`PDL_HTTP_PORT` 或外层反代端口。
- **回答或文档外发边界不清**：见[外部模型与数据边界](../README.md#外部模型与数据边界)，云端 Chat/Embedding 都会接收相应文本数据。

相关文档：`docs/production-deployment.md`、`docs/operations-health.md`、`docs/backup-restore.md`、`docs/release.md`。
