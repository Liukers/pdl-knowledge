#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP_DIR="$(mktemp -d)"
GO_PID=""
AI_PID=""
CREATED_SETTING=0
set -a
. "$ROOT_DIR/deploy/.env"
set +a
COMPOSE=(docker compose -p pdl-knowledge --env-file "$ROOT_DIR/deploy/.env" -f "$ROOT_DIR/deploy/docker-compose.yml")
mysql_app() { "${COMPOSE[@]}" exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" exec mysql -u"$MYSQL_USER" --batch --skip-column-names "$@"' sh "$@"; }
cleanup() {
  if [[ -n "$GO_PID" ]]; then kill "$GO_PID" >/dev/null 2>&1 || true; wait "$GO_PID" 2>/dev/null || true; fi
  if [[ -n "$AI_PID" ]]; then kill "$AI_PID" >/dev/null 2>&1 || true; wait "$AI_PID" 2>/dev/null || true; fi
  mysql_app "$PDL_MYSQL_DATABASE" -e "DELETE FROM kb_member WHERE kb_id IN (SELECT id FROM knowledge_base WHERE name = 'AUDIT_REQUEST_ID审计验收'); DELETE FROM knowledge_base WHERE name = 'AUDIT_REQUEST_ID审计验收'; DELETE FROM system_user WHERE username = 'audit_guest';" >/dev/null 2>&1 || true
  if [[ "$CREATED_SETTING" == "1" ]]; then rm -f -- "$ROOT_DIR/api/setting.yaml"; fi
  rm -rf -- "$TMP_DIR"
}
trap cleanup EXIT
if ! command -v go >/dev/null && [[ -x "$HOME/go/bin/go" ]]; then export PATH="$HOME/go/bin:$PATH"; fi
if [[ -e "$ROOT_DIR/api/setting.yaml" ]]; then echo "拒绝覆盖 api/setting.yaml" >&2; exit 1; fi
export ROOT_DIR TMP_DIR
python3 - <<'PY'
import os
from pathlib import Path
root = Path(os.environ["ROOT_DIR"])
config = (root / "api/setting.example.yaml").read_text().replace("addr: 8080", "addr: 18080", 1)
config = config.replace("signing-key: please-change-me-use-openssl-rand-base64-48", f"signing-key: {os.environ['PDL_JWT_SECRET']}", 1)
config = config.replace("log-mode: info", "log-mode: warn", 1).replace("director: logs", f"director: {os.environ['TMP_DIR']}/logs", 1)
target = root / "api/setting.yaml"
target.write_text(config)
target.chmod(0o600)
PY
CREATED_SETTING=1
mysql_app "$PDL_MYSQL_DATABASE" -e "DELETE FROM ai_audit_log WHERE request_id IN ('11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222','33333333-3333-4333-8333-333333333333','44444444-4444-4444-8444-444444444444');"
(cd "$ROOT_DIR/api" && go run main.go -db) >"$TMP_DIR/migration.log" 2>&1
(cd "$ROOT_DIR/api" && go build -o "$TMP_DIR/api-server" .)
(cd "$ROOT_DIR/ai" && .venv/bin/alembic upgrade head) >/dev/null 2>&1
(cd "$ROOT_DIR/ai" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000 --log-level warning) >"$TMP_DIR/ai.log" 2>&1 &
AI_PID=$!
(cd "$ROOT_DIR/api" && GOVUEADMIN_TEST_CAPTCHA=0000 "$TMP_DIR/api-server") >"$TMP_DIR/go.log" 2>&1 &
GO_PID=$!
for _ in $(seq 1 30); do if curl --silent --fail http://127.0.0.1:18080/healthz >/dev/null 2>&1 && curl --silent --fail -H "X-Service-Token: $PDL_SERVICE_TOKEN" http://127.0.0.1:18000/internal/health >/dev/null 2>&1; then break; fi; sleep 1; done
cd "$ROOT_DIR/ai"
.venv/bin/python - <<'PY'
import httpx

base = "http://127.0.0.1:18080"
def login(client, username, password):
    captcha = client.get(base + "/api/v1/system/captcha").json()["data"]["captchaId"]
    response = client.post(base + "/api/v1/system/login", json={"username":username,"password":password,"captchaId":captcha,"captchaCode":"0000"})
    return response.json()["data"]["token"]
with httpx.Client(timeout=15) as client:
    admin_token = login(client, "admin", "admin123")
    admin = {"Authorization": "Bearer " + admin_token}
    created_user = client.post(base + "/api/v1/system/users", headers=admin, json={"username":"audit_guest","password":"Test123!","roleId":2,"status":1})
    assert created_user.json()["code"] == 200, created_user.text
    user_id = created_user.json()["data"]
    kb = client.post(base + "/api/v1/knowledge-bases", headers=admin, json={"name":"AUDIT_REQUEST_ID审计验收"})
    kb_id = kb.json()["id"]
    success = client.patch(base + f"/api/v1/knowledge-bases/{kb_id}", headers={**admin,"X-Request-ID":"11111111-1111-4111-8111-111111111111"}, json={"description":"成功审计"})
    assert success.status_code == 200
    guest_token = login(client, "audit_guest", "Test123!")
    guest = {"Authorization":"Bearer " + guest_token,"X-Request-ID":"22222222-2222-4222-8222-222222222222"}
    forbidden = client.patch(base + f"/api/v1/knowledge-bases/{kb_id}", headers=guest, json={"description":"越权"})
    assert forbidden.status_code == 403 and forbidden.json()["request_id"] == guest["X-Request-ID"]
    members = client.put(base + f"/api/v1/knowledge-bases/{kb_id}/members", headers={**admin,"X-Request-ID":"33333333-3333-4333-8333-333333333333"}, json={"members":[{"user_id":1,"role":"kb_admin"}]})
    assert members.status_code == 200
    deleted = client.delete(base + f"/api/v1/knowledge-bases/{kb_id}", headers={**admin,"X-Request-ID":"44444444-4444-4444-8444-444444444444"})
    assert deleted.status_code == 200
    client.delete(base + f"/api/v1/system/users/{user_id}", headers=admin)
print("PASS real success and forbidden requests")
PY
for check in \
  "11111111-1111-4111-8111-111111111111|knowledge_base.update|success" \
  "22222222-2222-4222-8222-222222222222|knowledge_base.update|forbidden" \
  "33333333-3333-4333-8333-333333333333|knowledge_base.members.save|success" \
  "44444444-4444-4444-8444-444444444444|knowledge_base.delete|success"; do
  IFS='|' read -r request_id action result <<<"$check"
  actual="$(mysql_app "$PDL_MYSQL_DATABASE" -e "SELECT CONCAT(action, '|', result) FROM ai_audit_log WHERE request_id = '$request_id';" | tr -d '[:space:]')"
  if [[ "$actual" != "$action|$result" ]]; then echo "审计校验失败 $request_id: $actual" >&2; exit 1; fi
done
SENSITIVE_COLUMNS="$(mysql_app "$PDL_MYSQL_DATABASE" -e "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'ai_audit_log' AND column_name IN ('request_body','response_body','password','api_key','question');" | tr -d '[:space:]')"
test "$SENSITIVE_COLUMNS" = "0"
echo "AUDIT_REQUEST_ID ACCEPTANCE PASSED"
