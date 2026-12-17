#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CANDIDATE="recall-v1"
MANIFEST="$ROOT_DIR/deploy/release-candidates/$CANDIDATE.json"
TMP_DIR="$(mktemp -d)"
ORIGINAL_ENV="${PDL_ENV_FILE:-$ROOT_DIR/deploy/.env}"
set -a; . "$ORIGINAL_ENV" 2>/dev/null; set +a
. "$ROOT_DIR/deploy/scripts/select-chat-profile.sh"
SUFFIX="$(python3 -c 'import uuid; print(uuid.uuid4().hex[:8])')"
export PDL_PROD_NAME="pdl-recall-$SUFFIX"
export PDL_PROD_PROJECT="$PDL_PROD_NAME"
export PDL_PROD_ENV="$TMP_DIR/prod.env"
export ROOT_DIR TMP_DIR
prod_compose() { docker compose -p "$PDL_PROD_PROJECT" --env-file "$PDL_PROD_ENV" -f "$ROOT_DIR/deploy/docker-compose.prod.yml" "$@"; }
cleanup() {
  status=$?
  if [[ "$status" != "0" ]]; then prod_compose logs --no-color >"$TMP_DIR/compose.log" 2>&1 || true; fi
  prod_compose down -v >/dev/null 2>&1 || true
  if [[ "$status" == "0" ]]; then rm -rf -- "$TMP_DIR"; else echo "DEBUG_LOG_DIR=$TMP_DIR"; fi
}
trap cleanup EXIT
ai/.venv/bin/python - <<'PY'
import json
import os
import re
import shlex
from pathlib import Path
from sqlalchemy.engine import make_url
manifest = json.loads((Path(os.environ['ROOT_DIR']) / 'deploy/release-candidates/recall-v1.json').read_text())
values = {key: os.environ.get(key, '') for key in (
    'PDL_MYSQL_ROOT_PASSWORD','PDL_MYSQL_DATABASE','PDL_MYSQL_USER','PDL_MYSQL_PASSWORD',
    'PDL_POSTGRES_DATABASE','PDL_POSTGRES_USER','PDL_POSTGRES_PASSWORD',
    'PDL_MINIO_ROOT_USER','PDL_MINIO_ROOT_PASSWORD','PDL_MINIO_ACCESS_KEY','PDL_MINIO_SECRET_KEY','PDL_MINIO_BUCKET',
    'PDL_SERVICE_TOKEN','PDL_JWT_SECRET','PDL_CHAT_BASE_URL','PDL_CHAT_API_KEY','PDL_CHAT_MODEL',
    'PDL_EMBEDDING_BASE_URL','PDL_EMBEDDING_API_KEY','PDL_EMBEDDING_MODEL','PDL_EMBEDDING_DIMENSIONS',
)}
values.update({
    'PDL_PROD_NAME': os.environ['PDL_PROD_NAME'],'PDL_PROD_PROJECT': os.environ['PDL_PROD_PROJECT'],
    'PDL_MYSQL_DSN': re.sub(r'@tcp\(([^:/]+):(\d+)\)', r'@tcp(mysql:3306)', os.environ['PDL_MYSQL_DSN']),
    'PDL_PG_DSN': make_url(os.environ['PDL_PG_DSN']).set(host='postgres', port=5432).render_as_string(hide_password=False),
    'PDL_CHAT_VENDOR': 'aliyun','PDL_CHAT_THINKING_MODE': 'disabled','PDL_CHAT_TEMPERATURE': '',
    'PDL_API_IMAGE': manifest['images']['api']['reference'],
    'PDL_AI_IMAGE': manifest['images']['ai']['reference'],
    'PDL_WEB_IMAGE': manifest['images']['web']['reference'],
    'PDL_HTTP_BIND': '127.0.0.1','PDL_HTTP_PORT': '18082','PDL_RELEASE_VERSION': manifest['candidate'],
    'PDL_UPLOAD_MAX_CONCURRENCY': '2','GOVUEADMIN_TEST_CAPTCHA': '0000',
})
path = Path(os.environ['PDL_PROD_ENV'])
path.write_text('\n'.join(f'{key}={shlex.quote(value)}' for key, value in values.items()) + '\n')
path.chmod(0o600)
PY
set -a; . "$PDL_PROD_ENV"; set +a
prod_compose up -d
ready=0
for _ in $(seq 1 90); do
  if curl --silent --fail http://127.0.0.1:18082/api/v1/system/captcha >/dev/null 2>&1; then ready=1; break; fi
  sleep 2
done
test "$ready" = "1"
for file in golden-source.md questions.json review-source.md review.json; do
  if [[ "$file" == *.md ]]; then source_dir="$ROOT_DIR/tests/fixtures"; else source_dir="$ROOT_DIR/tests/golden"; fi
  prod_compose cp "$source_dir/$file" "ai:/tmp/recall-$file"
done
prod_compose cp "$MANIFEST" ai:/tmp/recall-candidate.json
if [[ -n "${RECALL_SOURCE_COMMIT:-}" ]]; then
  SOURCE_COMMIT="$RECALL_SOURCE_COMMIT"
elif git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  SOURCE_COMMIT="$(git rev-parse HEAD)"
else
  SOURCE_COMMIT="snapshot"
fi
prod_compose exec -T -e RECALL_SOURCE_COMMIT="$SOURCE_COMMIT" ai python - <"$ROOT_DIR/tests/acceptance/recall_runtime.py"
prod_compose cp ai:/tmp/recall-runtime.json "$TMP_DIR/recall-runtime.json"
python3 - <<'PY'
import json
import os
from pathlib import Path
root = Path(os.environ['ROOT_DIR'])
path = Path(os.environ['TMP_DIR']) / 'recall-runtime.json'
manifest = json.loads((root / 'deploy/release-candidates/recall-v1.json').read_text())
runtime = json.loads(path.read_text())
runtime['image_digests'] = {name: item['digest'] for name, item in manifest['images'].items()}
path.write_text(json.dumps(runtime, ensure_ascii=False))
PY
ai/.venv/bin/python tests/acceptance/recall_verify.py "$TMP_DIR/recall-runtime.json"
echo "RECALL EVALUATION PASSED"
