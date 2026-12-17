#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SOURCE="${1:?用法: restore.sh <备份目录>}"
ENV_FILE="${PDL_ENV_FILE:-$ROOT_DIR/deploy/.env}"
set -a
. "$ENV_FILE"
set +a
COMPOSE_FILE="${PDL_COMPOSE_FILE:-$ROOT_DIR/deploy/docker-compose.yml}"
COMPOSE=(docker compose -p "${PDL_COMPOSE_PROJECT:-pdl-knowledge}" --env-file "$ENV_FILE" -f "$COMPOSE_FILE")
export SOURCE
python3 - <<'PY'
import hashlib, json, os
from pathlib import Path
source = Path(os.environ['SOURCE'])
manifest = json.loads((source / 'manifest.json').read_text())
for name, expected in manifest['files'].items():
    content = (source / name).read_bytes()
    assert hashlib.sha256(content).hexdigest() == expected['sha256'], f'备份哈希不匹配: {name}'
for name, expected in manifest['minio_files'].items():
    content = (source / 'minio' / name).read_bytes()
    assert hashlib.sha256(content).hexdigest() == expected, f'MinIO 备份哈希不匹配: {name}'
print('PASS backup checksums')
PY
mysql_tables="$("${COMPOSE[@]}" exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --batch --skip-column-names -e "SELECT count(*) FROM information_schema.tables WHERE table_schema = '\''$MYSQL_DATABASE'\'';"' | tr -d '\r\n')"
if [[ "$mysql_tables" != "0" ]]; then echo "拒绝恢复到非空 MySQL 数据库" >&2; exit 1; fi
pg_tables="$("${COMPOSE[@]}" exec -T postgres psql -U "$PDL_POSTGRES_USER" -d "$PDL_POSTGRES_DATABASE" --tuples-only --no-align -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';" | tr -d '\r\n')"
if [[ "$pg_tables" != "0" ]]; then echo "拒绝恢复到非空 PostgreSQL 数据库" >&2; exit 1; fi
"${COMPOSE[@]}" exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot "$MYSQL_DATABASE"' <"$SOURCE/mysql.sql"
"${COMPOSE[@]}" exec -T postgres pg_restore -U "$PDL_POSTGRES_USER" -d "$PDL_POSTGRES_DATABASE" --no-owner --no-privileges --exit-on-error <"$SOURCE/postgresql.dump"
docker run --rm --entrypoint sh --user "$(id -u):$(id -g)" --network "${PDL_NETWORK_NAME:-pdl_knowledge_network}" \
  -e HOME=/tmp \
  -e MINIO_ROOT_USER="$PDL_MINIO_ROOT_USER" \
  -e MINIO_ROOT_PASSWORD="$PDL_MINIO_ROOT_PASSWORD" \
  -e PDL_MINIO_BUCKET="$PDL_MINIO_BUCKET" \
  -v "$SOURCE/minio:/backup/minio:ro" \
  minio/mc:RELEASE.2025-08-13T08-35-41Z -c 'mc alias set target http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null && mc mirror --overwrite /backup/minio "target/$PDL_MINIO_BUCKET"'
export ROOT_DIR
if [[ "${PDL_RESTORE_USE_AI:-0}" == "1" ]]; then
  "${COMPOSE[@]}" up -d --wait ai
  "${COMPOSE[@]}" cp "$SOURCE/manifest.json" ai:/tmp/manifest.json
  RESTORE_RUNNER=("${COMPOSE[@]}" exec -T -e SOURCE=/tmp ai python)
else
  RESTORE_RUNNER=(env PYTHONPATH="$ROOT_DIR/ai" "$ROOT_DIR/ai/.venv/bin/python")
fi
"${RESTORE_RUNNER[@]}" - <<'PY'
import json, os
from pathlib import Path
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import Document, EmbeddingSpace
source = Path(os.environ['SOURCE'])
manifest = json.loads((source / 'manifest.json').read_text())
engine = create_engine(get_settings().pg_dsn)
with Session(engine) as session:
    active = session.scalar(select(EmbeddingSpace).where(EmbeddingSpace.status == 'active'))
    versions = {str(value.id): value.current_version for value in session.scalars(select(Document))}
    alembic = session.execute(text('SELECT version_num FROM alembic_version')).scalar()
    chunks = session.execute(text('SELECT count(*) FROM document_chunk')).scalar()
    conversations = session.execute(text('SELECT count(*) FROM conversation')).scalar()
assert alembic == manifest['alembic_version']
assert active.generation == manifest['embedding_space']['generation']
assert active.model == manifest['embedding_space']['model']
assert active.dimensions == manifest['embedding_space']['dimensions']
assert versions == manifest['document_current_versions']
assert chunks == manifest['document_chunk_count']
assert conversations == manifest['conversation_count']
print(json.dumps({'status': 'restored', 'alembic': alembic, 'generation': active.generation, 'documents': len(versions), 'chunks': chunks, 'conversations': conversations}, ensure_ascii=False))
PY
