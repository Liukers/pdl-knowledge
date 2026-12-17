# 生产 Compose 部署

## 容器与网络

`deploy/docker-compose.prod.yml` 定义 8 个常驻容器：

```text
Nginx → Web、Go API → AI → PostgreSQL、MinIO
                   ↘ MySQL
Worker → PostgreSQL、MinIO、真实 Provider
```

MySQL、PostgreSQL、MinIO、AI、Worker、API 和 Web 均不发布宿主机端口，只有 Nginx 默认绑定 `127.0.0.1:80`。`minio-init` 是一次性初始化任务，不计入常驻容器。

生产默认不设置验证码旁路。`GOVUEADMIN_TEST_CAPTCHA` 仅本地自动化验收临时设为 `0000`，交付环境必须为空。

## 配置

复制本地环境并设置：

- 数据库、MinIO、服务令牌和 JWT 随机密钥。
- `PDL_MYSQL_DSN` 指向 `mysql:3306`。
- `PDL_PG_DSN` 指向 `postgres:5432`。
- 真实 Chat/Embedding Profile。
- `PDL_PROD_NAME`、`PDL_PROD_PROJECT` 和三个镜像标签。
- `PDL_HTTP_BIND`、`PDL_HTTP_PORT`；对公网部署时结合防火墙和 HTTPS。

密钥只存在本地 env，不进入镜像或 Git。镜像内不包含真实 `api/setting.yaml`。

## 构建与启动

```bash
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build ai
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build api
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml build web
docker compose --env-file deploy/.env -f deploy/docker-compose.prod.yml up -d
```

API 启动先执行幂等 Go migration；AI 先执行 Alembic，Worker 等 AI 健康后启动。Nginx 对 `/api/v1/chat/completions` 使用 HTTP/1.1、关闭 proxy buffering/cache/gzip，并设置 300 秒读写超时。

## 资源预算

| 容器 | CPU 上限 | 内存上限 |
| --- | ---: | ---: |
| MySQL / PostgreSQL | 各 0.35 | 各 768MiB |
| MinIO | 0.10 | 256MiB |
| AI | 0.35 | 512MiB |
| Worker | 0.45 | 512MiB |
| Go API | 0.20 | 256MiB |
| Web / Nginx | 各 0.10 | 各 64MiB |
| 合计 | 2.00 | 3200MiB |

该预算为独立 2C4G 环境预留系统余量。在 4C8G 宿主机设置这些容器限额只能证明 Compose 限额基线，不能冒充独立 2C4G 验收。

## 验收与运维

- 八容器、端口隔离、浏览器、重启持久化和资源验收结果见 `docs/release.md`。
- 健康检查见 `docs/operations-health.md`。
- 备份恢复见 `docs/backup-restore.md`。
- 生产域名和 TLS 证书在真实交付环境配置；本地 HTTP 验收不宣称已具备公网 HTTPS。
