#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${PDL_ENV_FILE:-$ROOT_DIR/deploy/.env}"
set -a
. "$ENV_FILE"
set +a
COMPOSE_FILE="${PDL_COMPOSE_FILE:-$ROOT_DIR/deploy/docker-compose.yml}"
COMPOSE=(docker compose -p "${PDL_COMPOSE_PROJECT:-pdl-knowledge}" --env-file "$ENV_FILE" -f "$COMPOSE_FILE")
BACKUP_ROOT="${PDL_BACKUP_ROOT:-$ROOT_DIR/backups}"
BACKUP_ID="pdl-$(date -u +%Y%m%dT%H%M%SZ)-$(python3 -c 'import uuid; print(uuid.uuid4().hex[:8])')"
TARGET="$BACKUP_ROOT/$BACKUP_ID"
CONTAINER_TARGET=""
mkdir -p "$TARGET/minio"
chmod 700 "$BACKUP_ROOT" "$TARGET"
backup_alert() {
  if [[ "${PDL_BACKUP_USE_AI:-0}" == "1" ]]; then
    "${COMPOSE[@]}" exec -T ai python -m app.health_alerts record \
      --category backup --object-id "$PDL_MINIO_BUCKET" --status "$1" \
      --job-id "$BACKUP_ID" --message "数据库或对象存储备份失败" >/dev/null 2>&1 || true
  else
    PYTHONPATH="$ROOT_DIR/ai" "$ROOT_DIR/ai/.venv/bin/python" -m app.health_alerts record \
      --category backup --object-id "$PDL_MINIO_BUCKET" --status "$1" \
      --job-id "$BACKUP_ID" --message "数据库或对象存储备份失败" >/dev/null 2>&1 || true
  fi
}
cleanup() {
  status=$?
  if [[ "$status" != "0" ]]; then backup_alert failed; fi
  if [[ -n "$CONTAINER_TARGET" ]]; then
    "${COMPOSE[@]}" exec -T ai rm -rf -- "$CONTAINER_TARGET" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT
"${COMPOSE[@]}" exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --routines --triggers --set-gtid-purged=OFF "$MYSQL_DATABASE"' >"$TARGET/mysql.sql"
"${COMPOSE[@]}" exec -T postgres pg_dump -U "$PDL_POSTGRES_USER" -d "$PDL_POSTGRES_DATABASE" --format=custom --no-owner --no-privileges >"$TARGET/postgresql.dump"
docker run --rm --entrypoint sh --user "$(id -u):$(id -g)" --network "${PDL_NETWORK_NAME:-pdl_knowledge_network}" \
  -e HOME=/tmp \
  -e MINIO_ROOT_USER="$PDL_MINIO_ROOT_USER" \
  -e MINIO_ROOT_PASSWORD="$PDL_MINIO_ROOT_PASSWORD" \
  -e PDL_MINIO_BUCKET="$PDL_MINIO_BUCKET" \
  -v "$TARGET/minio:/backup/minio" \
  minio/mc:RELEASE.2025-08-13T08-35-41Z -c 'mc alias set source http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null && mc mirror --overwrite "source/$PDL_MINIO_BUCKET" /backup/minio'
export ROOT_DIR TARGET HOST_TARGET="$TARGET"
if [[ "${PDL_BACKUP_USE_AI:-0}" == "1" ]]; then
  CONTAINER_TARGET="/tmp/$BACKUP_ID"
  "${COMPOSE[@]}" cp "$TARGET" "ai:$CONTAINER_TARGET"
  MANIFEST_RUNNER=("${COMPOSE[@]}" exec -T -e ROOT_DIR=/app -e TARGET="$CONTAINER_TARGET" -e HOST_TARGET="$TARGET" ai python)
else
  MANIFEST_RUNNER=(env PYTHONPATH="$ROOT_DIR/ai" "$ROOT_DIR/ai/.venv/bin/python")
fi
"${MANIFEST_RUNNER[@]}" - <<'PY'
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import Document, EmbeddingSpace
root = Path(os.environ['ROOT_DIR'])
target = Path(os.environ['TARGET'])
settings = get_settings()
engine = create_engine(settings.pg_dsn)
with Session(engine) as session:
    active = session.scalar(select(EmbeddingSpace).where(EmbeddingSpace.status == 'active'))
    versions = {str(value.id): value.current_version for value in session.scalars(select(Document))}
    alembic = session.execute(text('SELECT version_num FROM alembic_version')).scalar()
    chunk_count = session.execute(text('SELECT count(*) FROM document_chunk')).scalar()
    conversation_count = session.execute(text('SELECT count(*) FROM conversation')).scalar()
engine.dispose()
files = {}
for name in ('mysql.sql', 'postgresql.dump'):
    content = (target / name).read_bytes()
    files[name] = {'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)}
minio_files = {}
for path in sorted((target / 'minio').rglob('*')):
    if path.is_file():
        content = path.read_bytes()
        minio_files[str(path.relative_to(target / 'minio'))] = hashlib.sha256(content).hexdigest()
manifest = {
    'schema_version': 1,
    'created_at': datetime.now(UTC).isoformat(),
    'files': files,
    'minio_files': minio_files,
    'minio_object_count': len(minio_files),
    'alembic_version': alembic,
    'embedding_space': {
        'id': str(active.id),
        'generation': active.generation,
        'provider': active.provider,
        'model': active.model,
        'dimensions': active.dimensions,
    },
    'document_current_versions': versions,
    'document_chunk_count': chunk_count,
    'conversation_count': conversation_count,
}
(target / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
os.chmod(target / 'manifest.json', 0o600)
print(json.dumps({'backup_dir': os.environ.get('HOST_TARGET', str(target)), 'manifest': files, 'minio_objects': len(minio_files)}, ensure_ascii=False))
PY
if [[ "${PDL_BACKUP_USE_AI:-0}" == "1" ]]; then
  "${COMPOSE[@]}" cp "ai:$CONTAINER_TARGET/manifest.json" "$TARGET/manifest.json"
fi
backup_alert resolved
chmod -R u=rwX,go= "$TARGET"
RETENTION_DAYS="${PDL_BACKUP_RETENTION_DAYS:-14}" BACKUP_ROOT="$BACKUP_ROOT" python3 - <<'PY'
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
root = Path(os.environ['BACKUP_ROOT'])
cutoff = datetime.now(UTC) - timedelta(days=int(os.environ['RETENTION_DAYS']))
for path in root.glob('pdl-*'):
    if not path.is_dir() or not (path / 'manifest.json').exists():
        continue
    created = datetime.strptime(path.name.split('-')[1], '%Y%m%dT%H%M%SZ').replace(tzinfo=UTC)
    if created < cutoff:
        import shutil
        shutil.rmtree(path)
PY
