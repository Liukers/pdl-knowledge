#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP_DIR="$(mktemp -d)"
AI_PID=""
GO_PID=""
WEB_PID=""
CREATED_SETTING=0
set -a
. "$ROOT_DIR/deploy/.env"
set +a
export PDL_AI_INTERNAL_URL="http://127.0.0.1:18000"
cleanup() {
  for pid in "$WEB_PID" "$GO_PID" "$AI_PID"; do if [[ -n "$pid" ]]; then kill "$pid" >/dev/null 2>&1 || true; wait "$pid" 2>/dev/null || true; fi; done
  if [[ "$CREATED_SETTING" == "1" ]]; then rm -f -- "$ROOT_DIR/api/setting.yaml"; fi
  rm -rf -- "$TMP_DIR"
}
trap cleanup EXIT
if ! command -v go >/dev/null && [[ -x "$HOME/go/bin/go" ]]; then export PATH="$HOME/go/bin:$PATH"; fi
. "$HOME/.nvm/nvm.sh"
nvm use 22.20.0 >/dev/null
corepack enable
if [[ -e "$ROOT_DIR/api/setting.yaml" ]]; then echo "拒绝覆盖 api/setting.yaml" >&2; exit 1; fi
export ROOT_DIR TMP_DIR
python3 - <<'PY'
import os
from pathlib import Path
root = Path(os.environ["ROOT_DIR"])
config = (root / "api/setting.example.yaml").read_text().replace("addr: 8080", "addr: 18080", 1)
config = config.replace("signing-key: please-change-me-use-openssl-rand-base64-48", f"signing-key: {os.environ['PDL_JWT_SECRET']}", 1)
config = config.replace("log-mode: info", "log-mode: warn", 1).replace("director: logs", f"director: {os.environ['TMP_DIR']}/logs", 1)
config = config.replace("http://localhost:8848", "http://127.0.0.1:8848", 1)
target = root / "api/setting.yaml"
target.write_text(config)
target.chmod(0o600)
PY
CREATED_SETTING=1
(cd "$ROOT_DIR/api" && go run main.go -db) >"$TMP_DIR/mysql.log" 2>&1
(cd "$ROOT_DIR/ai" && .venv/bin/alembic upgrade head) >"$TMP_DIR/postgres.log" 2>&1
(cd "$ROOT_DIR/api" && go build -o "$TMP_DIR/api-server" .)
(cd "$ROOT_DIR/ai" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000 --log-level warning) >"$TMP_DIR/ai.log" 2>&1 &
AI_PID=$!
(cd "$ROOT_DIR/api" && GOVUEADMIN_TEST_CAPTCHA=0000 "$TMP_DIR/api-server") >"$TMP_DIR/go.log" 2>&1 &
GO_PID=$!
(cd "$ROOT_DIR/web" && VITE_ROUTER_HISTORY=hash VITE_PUBLIC_PATH=/ VITE_PROXY_TARGET=http://127.0.0.1:18080 corepack pnpm dev --host 127.0.0.1 --port 8848) >"$TMP_DIR/web.log" 2>&1 &
WEB_PID=$!
for _ in $(seq 1 60); do
  if curl --silent --fail http://127.0.0.1:8848 >/dev/null 2>&1 && curl --silent --fail http://127.0.0.1:18080/healthz >/dev/null 2>&1 && curl --silent --fail -H "X-Service-Token: $PDL_SERVICE_TOKEN" http://127.0.0.1:18000/internal/health >/dev/null 2>&1; then break; fi
  sleep 1
done
BROWSER_BIN="$HOME/.cache/ms-playwright/chromium_headless_shell-1194/chrome-linux/headless_shell"
missing_libs="$(ldd "$BROWSER_BIN" 2>/dev/null | awk '/not found/ {print}')"
if [[ -n "$missing_libs" ]]; then
  mkdir -p "$TMP_DIR/browser-libs"
  (cd "$TMP_DIR/browser-libs" && apt-get download libnspr4 libnss3)
  for package in "$TMP_DIR/browser-libs"/*.deb; do dpkg-deb -x "$package" "$TMP_DIR/browser-libs/root"; done
  export LD_LIBRARY_PATH="$TMP_DIR/browser-libs/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
cd "$ROOT_DIR/ai"
.venv/bin/python "$ROOT_DIR/tests/security/boundary.py"
echo "SECURITY_BOUNDARY ACCEPTANCE PASSED"
