#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="$ROOT_DIR/deploy/.env"
TMP_DIR=""
AI_PID=""
GO_PID=""
WORKER_PID=""
CREATED_SETTING=0
AI_URL="http://127.0.0.1:18000"
GO_URL="http://127.0.0.1:18080"

set -a
# shellcheck source=/dev/null
. "$ENV_FILE"
set +a
export PDL_AI_INTERNAL_URL="$AI_URL"

cleanup() {
  if [[ -n "$WORKER_PID" ]]; then kill "$WORKER_PID" >/dev/null 2>&1 || true; wait "$WORKER_PID" 2>/dev/null || true; fi
  if [[ -n "$GO_PID" ]]; then kill "$GO_PID" >/dev/null 2>&1 || true; wait "$GO_PID" 2>/dev/null || true; fi
  if [[ -n "$AI_PID" ]]; then kill "$AI_PID" >/dev/null 2>&1 || true; wait "$AI_PID" 2>/dev/null || true; fi
  if [[ "$CREATED_SETTING" == "1" ]]; then rm -f -- "$ROOT_DIR/api/setting.yaml"; fi
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then rm -rf -- "$TMP_DIR"; fi
}
trap cleanup EXIT

if ! command -v go >/dev/null && [[ -x "$HOME/go/bin/go" ]]; then export PATH="$HOME/go/bin:$PATH"; fi
if [[ -e "$ROOT_DIR/api/setting.yaml" ]]; then echo "拒绝覆盖 api/setting.yaml" >&2; exit 1; fi
TMP_DIR="$(mktemp -d)"
export ROOT_DIR TMP_DIR
python3 - <<'PY'
import os
from pathlib import Path
root = Path(os.environ["ROOT_DIR"])
config = (root / "api/setting.example.yaml").read_text()
config = config.replace("addr: 8080", "addr: 18080", 1)
config = config.replace("signing-key: please-change-me-use-openssl-rand-base64-48", f"signing-key: {os.environ['PDL_JWT_SECRET']}", 1)
config = config.replace("log-mode: info", "log-mode: warn", 1)
config = config.replace("director: logs", f"director: {os.environ['TMP_DIR']}/go-files", 1)
target = root / "api/setting.yaml"
target.write_text(config)
target.chmod(0o600)
PY
CREATED_SETTING=1
(cd "$ROOT_DIR/api" && go run main.go -db) >"$TMP_DIR/main-mysql-migration.log" 2>&1
(cd "$ROOT_DIR/ai" && .venv/bin/alembic upgrade head) >"$TMP_DIR/main-postgres-migration.log" 2>&1

(cd "$ROOT_DIR/api" && go build -o "$TMP_DIR/api-server" .)
(cd "$ROOT_DIR/ai" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000 --log-level info) >"$TMP_DIR/ai.log" 2>&1 &
AI_PID=$!
(cd "$ROOT_DIR/api" && GOVUEADMIN_TEST_CAPTCHA=0000 "$TMP_DIR/api-server") >"$TMP_DIR/go.log" 2>&1 &
GO_PID=$!
(cd "$ROOT_DIR/ai" && .venv/bin/python -m app.worker --owner go-ai-internal-worker) >"$TMP_DIR/worker.log" 2>&1 &
WORKER_PID=$!

for _ in $(seq 1 60); do
  if curl --silent --fail --max-time 2 -H "X-Service-Token: $PDL_SERVICE_TOKEN" "$AI_URL/internal/health" >/dev/null 2>&1 && curl --silent --fail --max-time 2 "$GO_URL/healthz" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl --silent --show-error --fail --max-time 3 "$GO_URL/healthz" >/dev/null
if ! kill -0 "$AI_PID" 2>/dev/null || ! kill -0 "$GO_PID" 2>/dev/null || ! kill -0 "$WORKER_PID" 2>/dev/null; then
  echo "AI、Go 或 Worker 开发进程未能保持运行，可能存在端口占用" >&2
  exit 1
fi

request() {
  local name="$1" url="$2"
  shift 2
  curl --silent --show-error --max-time 10 -D "$TMP_DIR/$name.headers" -o "$TMP_DIR/$name.json" -w '%{http_code}' "$@" "$url" >"$TMP_DIR/$name.status"
}

request ai-missing "$AI_URL/internal/health"
request ai-wrong "$AI_URL/internal/health" -H "X-Service-Token: wrong-token"
request ai-ok "$AI_URL/internal/health" -H "X-Service-Token: $PDL_SERVICE_TOKEN" -H "X-Request-ID: 22222222-2222-2222-2222-222222222222" -H "X-User-ID: 999"
request go-missing "$GO_URL/api/v1/knowledge/health"
request go-invalid "$GO_URL/api/v1/knowledge/health" -H "Authorization: Bearer invalid-token"
request captcha "$GO_URL/api/v1/system/captcha"
CAPTCHA_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["data"]["captchaId"])' "$TMP_DIR/captcha.json")"
request login "$GO_URL/api/v1/system/login" -H 'Content-Type: application/json' --data "{\"username\":\"admin\",\"password\":\"admin123\",\"captchaId\":\"$CAPTCHA_ID\",\"captchaCode\":\"0000\"}"
ACCESS_TOKEN="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["data"]["token"])' "$TMP_DIR/login.json")"
request go-ok "$GO_URL/api/v1/knowledge/health" -H "Authorization: Bearer $ACCESS_TOKEN" -H "X-Request-ID: 33333333-3333-3333-3333-333333333333"

python3 - <<'PY'
import json
import os
from pathlib import Path
root = Path(os.environ["TMP_DIR"])
for name in ("ai-missing", "ai-wrong", "go-missing", "go-invalid"):
    assert (root / f"{name}.status").read_text() == "401", name
    body = json.loads((root / f"{name}.json").read_text())
    assert body["code"] == "UNAUTHORIZED" and body["request_id"], (name, body)
for name in ("ai-ok", "go-ok"):
    assert (root / f"{name}.status").read_text() == "200", name
    body = json.loads((root / f"{name}.json").read_text())
    assert body["status"] in ("ok", "degraded")
    assert body["checks"]["postgres"] == "ok"
    assert body["checks"]["minio"] == "ok"
go_health = json.loads((root / "go-ok.json").read_text())
assert go_health["checks"]["worker"] == "ok"
assert json.loads((root / "ai-ok.json").read_text())["request_id"] == "22222222-2222-2222-2222-222222222222"
assert json.loads((root / "go-ok.json").read_text())["request_id"] == "33333333-3333-3333-3333-333333333333"
assert "33333333-3333-3333-3333-333333333333" in (root / "ai.log").read_text()
assert "33333333-3333-3333-3333-333333333333" in (root / "go.log").read_text()
secret_names = ("PDL_SERVICE_TOKEN", "PDL_MYSQL_DSN", "PDL_PG_DSN", "PDL_MINIO_SECRET_KEY", "PDL_JWT_SECRET")
for log_name in ("ai.log", "go.log"):
    text = (root / log_name).read_text(errors="replace")
    for name in secret_names:
        value = os.environ.get(name, "")
        if len(value) >= 8:
            assert value not in text, f"{log_name} leaked {name}"
print("PASS JWT, service token, unified errors, real health checks, request_id and log redaction")
PY

LISTENERS="$(ss -ltn '( sport = :18000 or sport = :18080 )')"
if [[ "$LISTENERS" == *"0.0.0.0:18000"* || "$LISTENERS" == *"0.0.0.0:18080"* || "$LISTENERS" != *"127.0.0.1:18000"* ]]; then
  echo "开发服务必须只绑定回环地址" >&2
  exit 1
fi
echo "GO_AI_INTERNAL ACCEPTANCE PASSED"
