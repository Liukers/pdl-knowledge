#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="$ROOT_DIR/deploy/.env"
COMPOSE_FILE="$ROOT_DIR/deploy/docker-compose.yml"
SUFFIX="$(date +%s)_$$"
MYSQL_DB="pdl_m0_03_${SUFFIX}"
POSTGRES_DB="pdl_m0_03_${SUFFIX}"
REVISION="20261205_0015"
TMP_DIR=""
CREATED_SETTING=0
CREATED_MYSQL=0
CREATED_POSTGRES=0

if [[ ! -f "$ENV_FILE" ]]; then
  echo "缺少 deploy/.env，请先执行 deploy/scripts/init-dev-env.sh" >&2
  exit 1
fi
set -a
# shellcheck source=/dev/null
. "$ENV_FILE"
set +a

COMPOSE=(docker compose -p pdl-knowledge --env-file "$ENV_FILE" -f "$COMPOSE_FILE")

mysql_root() {
  "${COMPOSE[@]}" exec -T mysql sh -c \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --batch --skip-column-names "$@"' sh "$@"
}

mysql_app() {
  "${COMPOSE[@]}" exec -T mysql sh -c \
    'MYSQL_PWD="$MYSQL_PASSWORD" exec mysql -u"$MYSQL_USER" --batch --skip-column-names "$@"' sh "$@"
}

pg_admin() {
  "${COMPOSE[@]}" exec -T postgres sh -c \
    'exec psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres --tuples-only --no-align "$@"' sh "$@"
}

pg_test() {
  "${COMPOSE[@]}" exec -T -e PDL_TEST_DB="$POSTGRES_DB" postgres sh -c \
    'exec psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$PDL_TEST_DB" --tuples-only --no-align "$@"' sh "$@"
}

cleanup() {
  if [[ "$CREATED_SETTING" == "1" ]]; then
    rm -f -- "$ROOT_DIR/api/setting.yaml"
  fi
  if [[ "$CREATED_MYSQL" == "1" ]]; then
    mysql_root -e "REVOKE ALL PRIVILEGES ON \`$MYSQL_DB\`.* FROM '$PDL_MYSQL_USER'@'%'; DROP DATABASE IF EXISTS \`$MYSQL_DB\`;" >/dev/null 2>&1 || true
  fi
  if [[ "$CREATED_POSTGRES" == "1" ]]; then
    pg_admin -c "DROP DATABASE IF EXISTS $POSTGRES_DB WITH (FORCE);" >/dev/null 2>&1 || true
  fi
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
    rm -rf -- "$TMP_DIR"
  fi
}
trap cleanup EXIT

if ! command -v go >/dev/null && [[ -x "$HOME/go/bin/go" ]]; then
  export PATH="$HOME/go/bin:$PATH"
fi
for service in mysql postgres; do
  container_id="$("${COMPOSE[@]}" ps -q "$service")"
  if [[ "$(docker inspect -f '{{.State.Health.Status}}' "$container_id")" != "healthy" ]]; then
    echo "$service 不是 healthy，不能开始 DATABASE_MIGRATIONS 验收" >&2
    exit 1
  fi
done
if [[ ! -x "$ROOT_DIR/ai/.venv/bin/python" ]]; then
  echo "缺少 ai/.venv，请先按 docs/database-baseline.md 安装锁定依赖" >&2
  exit 1
fi
if [[ -e "$ROOT_DIR/api/setting.yaml" ]]; then
  echo "拒绝覆盖已存在的 api/setting.yaml" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
export ROOT_DIR TMP_DIR
python3 - <<'PY'
import os
from pathlib import Path

root = Path(os.environ["ROOT_DIR"])
source = (root / "api/setting.example.yaml").read_text()
config = source.replace(
    "signing-key: please-change-me-use-openssl-rand-base64-48",
    f"signing-key: {os.environ['PDL_JWT_SECRET']}",
    1,
)
config = config.replace("log-mode: info", "log-mode: warn", 1)
config = config.replace("director: logs", f"director: {os.environ['TMP_DIR']}/logs", 1)
target = root / "api/setting.yaml"
target.write_text(config)
target.chmod(0o600)
PY
CREATED_SETTING=1

mysql_root -e "CREATE DATABASE \`$MYSQL_DB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON \`$MYSQL_DB\`.* TO '$PDL_MYSQL_USER'@'%';"
CREATED_MYSQL=1
pg_admin -c "CREATE DATABASE $POSTGRES_DB WITH OWNER $PDL_POSTGRES_USER;"
CREATED_POSTGRES=1
MYSQL_TEST_DSN="${PDL_MYSQL_DSN/$PDL_MYSQL_DATABASE/$MYSQL_DB}"
POSTGRES_TEST_DSN="${PDL_PG_DSN/$PDL_POSTGRES_DATABASE/$POSTGRES_DB}"

for run in 1 2; do
  (
    cd "$ROOT_DIR/api"
    PDL_MYSQL_DSN="$MYSQL_TEST_DSN" go run main.go -db
  ) >"$TMP_DIR/mysql-$run.log" 2>&1
  echo "PASS MySQL empty/repeated migration run $run"
done

MYSQL_TABLES="$(mysql_app "$MYSQL_DB" -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE();" | tr -d '[:space:]')"
if [[ "$MYSQL_TABLES" != "18" ]]; then
  echo "MySQL 当前表数量应为 18，实际为 $MYSQL_TABLES" >&2
  exit 1
fi
if mysql_app "$MYSQL_DB" -e "INSERT INTO knowledge_base (id, name, created_by, created_at, updated_at) VALUES ('00000000-0000-0000-0000-000000000001', '', 1, UTC_TIMESTAMP(), UTC_TIMESTAMP());" >/dev/null 2>&1; then
  echo "MySQL 接受了空知识库名称" >&2
  exit 1
fi
mysql_app "$MYSQL_DB" -e "INSERT INTO kb_member (kb_id, user_id, role, created_at) VALUES ('00000000-0000-0000-0000-000000000001', 1, 'reader', UTC_TIMESTAMP());"
if mysql_app "$MYSQL_DB" -e "INSERT INTO kb_member (kb_id, user_id, role, created_at) VALUES ('00000000-0000-0000-0000-000000000001', 1, 'editor', UTC_TIMESTAMP());" >/dev/null 2>&1; then
  echo "MySQL 接受了重复知识库成员" >&2
  exit 1
fi
PROVIDER_SECRET_COLUMNS="$(mysql_app "$MYSQL_DB" -e "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'ai_provider_config' AND column_name IN ('api_key', 'api_secret', 'password');" | tr -d '[:space:]')"
if [[ "$PROVIDER_SECRET_COLUMNS" != "0" ]]; then
  echo "ai_provider_config 不应包含密钥值字段" >&2
  exit 1
fi
echo "PASS MySQL tables, name constraint and member uniqueness"

for run in 1 2; do
  (
    cd "$ROOT_DIR/ai"
    PDL_PG_DSN="$POSTGRES_TEST_DSN" .venv/bin/alembic upgrade head
  ) >"$TMP_DIR/postgres-$run.log" 2>&1
  echo "PASS PostgreSQL empty/repeated migration run $run"
done
CURRENT_REVISION="$(
  cd "$ROOT_DIR/ai"
  PDL_PG_DSN="$POSTGRES_TEST_DSN" .venv/bin/alembic current 2>/dev/null
)"
if [[ "$CURRENT_REVISION" != *"$REVISION (head)"* ]]; then
  echo "Alembic 当前版本异常：$CURRENT_REVISION" >&2
  exit 1
fi

PG_TABLES="$(pg_test -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';" | tr -d '[:space:]')"
if [[ "$PG_TABLES" != "19" ]]; then
  echo "PostgreSQL 当前表数量应为 19（含 alembic_version），实际为 $PG_TABLES" >&2
  exit 1
fi
VECTOR_TYPE="$(pg_test -c "SELECT format_type(atttypid, atttypmod) FROM pg_attribute WHERE attrelid = 'document_chunk'::regclass AND attname = 'embedding';" | tr -d '[:space:]')"
if [[ "$VECTOR_TYPE" != "vector(1024)" ]]; then
  echo "向量列类型异常：$VECTOR_TYPE" >&2
  exit 1
fi
for generation in 1 2; do
  HNSW_INDEX="$(pg_test -c "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ix_document_chunk_embedding_gen${generation}_hnsw';")"
  if [[ "$HNSW_INDEX" != *"USING hnsw"* || "$HNSW_INDEX" != *"vector_cosine_ops"* || "$HNSW_INDEX" != *"embedding_generation = ${generation}"* ]]; then
    echo "向量第 ${generation} 代 HNSW 索引异常" >&2
    exit 1
  fi
done
for index in ix_document_chunk_kb_version ix_ingest_job_status_lease ix_message_conversation_created ix_citation_message_ordinal; do
  if [[ "$(pg_test -c "SELECT COUNT(*) FROM pg_indexes WHERE schemaname = 'public' AND indexname = '$index';" | tr -d '[:space:]')" != "1" ]]; then
    echo "缺少 PostgreSQL 索引 $index" >&2
    exit 1
  fi
done

DOC_ID="00000000-0000-0000-0000-000000000011"
VERSION_ID="00000000-0000-0000-0000-000000000012"
pg_test -c "INSERT INTO document (id, kb_id, object_key, filename, mime_type) VALUES ('$DOC_ID', '$DOC_ID', 'database-migrations/probe', 'probe.md', 'text/markdown');" >/dev/null
pg_test -c "INSERT INTO document_version (id, document_id, version, object_key, filename, mime_type, content_hash, parser, embedding_model, chunker_version, embedding_space_id) VALUES ('$VERSION_ID', '$DOC_ID', 1, 'database-migrations/probe', 'probe.md', 'text/markdown', REPEAT('0', 64), 'markdown', 'fake-v1', 'v1', '00000000-0000-4000-8000-000000000001');" >/dev/null
if pg_test -c "INSERT INTO document_version (id, document_id, version, object_key, filename, mime_type, content_hash, parser, embedding_model, chunker_version, embedding_space_id) SELECT '00000000-0000-0000-0000-000000000013', document_id, version, object_key, filename, mime_type, content_hash, parser, embedding_model, chunker_version, embedding_space_id FROM document_version WHERE id = '$VERSION_ID';" >/dev/null 2>&1; then
  echo "PostgreSQL 接受了重复文档版本" >&2
  exit 1
fi
echo "PASS PostgreSQL revision, vector(1024), indexes and version uniqueness"

set +e
(
  cd "$ROOT_DIR/api"
  env -u PDL_MYSQL_DSN go run main.go -db
) >"$TMP_DIR/go-missing.log" 2>&1
GO_MISSING_STATUS=$?
(
  cd "$ROOT_DIR/ai"
  env -u PDL_PG_DSN .venv/bin/python -m app.config
) >"$TMP_DIR/python-missing.log" 2>&1
PYTHON_MISSING_STATUS=$?
set -e
if [[ "$GO_MISSING_STATUS" == "0" || "$PYTHON_MISSING_STATUS" == "0" ]]; then
  echo "缺少必需环境变量时服务配置必须失败" >&2
  exit 1
fi

export GO_MISSING_STATUS PYTHON_MISSING_STATUS
python3 - <<'PY'
import os
from pathlib import Path

root = Path(os.environ["TMP_DIR"])
logs = {path.name: path.read_text(errors="replace") for path in root.glob("*.log")}
for name in ("mysql-1.log", "mysql-2.log"):
    text = logs[name]
    for pattern in ("Error 1060", "Error 1061", "Error 1146", "Duplicate column name", "Duplicate key name", "doesn't exist"):
        if pattern in text:
            raise SystemExit(f"{name} 仍包含重复迁移或初始化顺序错误: {pattern}")
if "PDL_MYSQL_DSN" not in logs["go-missing.log"]:
    raise SystemExit("Go 缺失配置错误未指出 PDL_MYSQL_DSN")
if "PDL_PG_DSN" not in logs["python-missing.log"]:
    raise SystemExit("Python 缺失配置错误未指出 PDL_PG_DSN")
secret_names = (
    "PDL_MYSQL_DSN",
    "PDL_PG_DSN",
    "PDL_MYSQL_PASSWORD",
    "PDL_POSTGRES_PASSWORD",
    "PDL_MINIO_SECRET_KEY",
    "PDL_SERVICE_TOKEN",
    "PDL_JWT_SECRET",
    "PDL_CHAT_API_KEY",
    "PDL_EMBEDDING_API_KEY",
)
for log_name, text in logs.items():
    for name in secret_names:
        value = os.environ.get(name, "")
        if len(value) >= 8 and value in text:
            raise SystemExit(f"{log_name} 泄露了 {name}")
print("PASS missing configuration failures and secret-free logs")
PY

mysql_root -e "REVOKE ALL PRIVILEGES ON \`$MYSQL_DB\`.* FROM '$PDL_MYSQL_USER'@'%'; DROP DATABASE IF EXISTS \`$MYSQL_DB\`;"
CREATED_MYSQL=0
if [[ "$(mysql_root -e "SELECT COUNT(*) FROM mysql.db WHERE Db = '$MYSQL_DB' AND User = '$PDL_MYSQL_USER';" | tr -d '[:space:]')" != "0" ]]; then
  echo "临时 MySQL 授权未清理" >&2
  exit 1
fi

echo "DATABASE_MIGRATIONS ACCEPTANCE PASSED (MySQL $MYSQL_TABLES tables, PostgreSQL $PG_TABLES tables, Alembic $REVISION)"
