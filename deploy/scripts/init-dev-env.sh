#!/usr/bin/env bash
set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$DEPLOY_DIR/.env"

if [[ -e "$ENV_FILE" ]]; then
  echo "拒绝覆盖已存在的 $ENV_FILE" >&2
  exit 1
fi

command -v openssl >/dev/null
mysql_password="$(openssl rand -hex 32)"
postgres_password="$(openssl rand -hex 32)"
umask 077
{
  printf 'PDL_MYSQL_ROOT_PASSWORD=%s\n' "$(openssl rand -hex 32)"
  printf 'PDL_MYSQL_DATABASE=pdl_knowledge\n'
  printf 'PDL_MYSQL_USER=pdl\n'
  printf 'PDL_MYSQL_PASSWORD=%s\n' "$mysql_password"
  printf 'PDL_MYSQL_PORT=13306\n'
  printf 'PDL_POSTGRES_DATABASE=pdl_knowledge\n'
  printf 'PDL_POSTGRES_USER=pdl\n'
  printf 'PDL_POSTGRES_PASSWORD=%s\n' "$postgres_password"
  printf 'PDL_POSTGRES_PORT=15432\n'
  printf 'PDL_MINIO_ROOT_USER=pdl_admin\n'
  printf 'PDL_MINIO_ROOT_PASSWORD=%s\n' "$(openssl rand -hex 32)"
  printf 'PDL_MINIO_ACCESS_KEY=pdl_app\n'
  printf 'PDL_MINIO_SECRET_KEY=%s\n' "$(openssl rand -hex 32)"
  printf 'PDL_MINIO_BUCKET=pdl-knowledge\n'
  printf 'PDL_MINIO_API_PORT=19000\n'
  printf 'PDL_MINIO_CONSOLE_PORT=19001\n'
  printf "PDL_MYSQL_DSN='pdl:%s@tcp(127.0.0.1:13306)/pdl_knowledge?charset=utf8mb4&collation=utf8mb4_unicode_ci&parseTime=True&loc=UTC'\n" "$mysql_password"
  printf "PDL_PG_DSN='postgresql+psycopg://pdl:%s@127.0.0.1:15432/pdl_knowledge'\n" "$postgres_password"
  printf 'PDL_SERVICE_TOKEN=%s\n' "$(openssl rand -hex 32)"
  printf 'PDL_JWT_SECRET=%s\n' "$(openssl rand -hex 48)"
  printf 'PDL_MINIO_ENDPOINT=http://127.0.0.1:19000\n'
  printf 'PDL_AI_INTERNAL_URL=http://127.0.0.1:18000\n'
  printf 'PDL_CHAT_BASE_URL=\n'
  printf 'PDL_CHAT_API_KEY=\n'
  printf 'PDL_CHAT_MODEL=\n'
  printf 'PDL_EMBEDDING_BASE_URL=\n'
  printf 'PDL_EMBEDDING_API_KEY=\n'
  printf 'PDL_EMBEDDING_MODEL=\n'
  printf 'PDL_EMBEDDING_DIMENSIONS=1024\n'
} >"$ENV_FILE"

echo "已生成权限为 600 的 $ENV_FILE"
