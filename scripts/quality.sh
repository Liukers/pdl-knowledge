#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-all}"
WITH_INTEGRATION="${WITH_INTEGRATION:-0}"

if [[ -d "$HOME/go/bin" ]]; then export PATH="$HOME/go/bin:$PATH"; fi
if [[ -s "$HOME/.nvm/nvm.sh" ]]; then
  # shellcheck source=/dev/null
  . "$HOME/.nvm/nvm.sh"
  nvm use 22.20.0 >/dev/null
fi

go_fmt() {
  cd "$ROOT_DIR/api"
  unformatted="$(gofmt -l .)"
  if [[ -n "$unformatted" ]]; then echo "$unformatted"; return 1; fi
}

go_all() {
  go_fmt
  cd "$ROOT_DIR/api"
  go vet ./...
  go test -race ./...
  go build ./...
}

python_test() {
  cd "$ROOT_DIR/ai"
  .venv/bin/python -m pytest
}

python_all() {
  cd "$ROOT_DIR/ai"
  .venv/bin/python -m ruff format --check .
  .venv/bin/python -m ruff check .
  python_test
}

web_all() {
  cd "$ROOT_DIR/web"
  corepack enable
  corepack pnpm install --frozen-lockfile
  corepack pnpm lint:check
  corepack pnpm typecheck
  corepack pnpm test
  corepack pnpm build
  rm -rf -- dist
}

integration() {
  cd "$ROOT_DIR"
  tests/acceptance/database-migrations.sh
  tests/acceptance/go-ai-internal.sh
  tests/acceptance/business-contract.sh
}

case "$TARGET" in
  go-fmt) go_fmt ;;
  python-test) python_test ;;
  migration) cd "$ROOT_DIR" && tests/acceptance/database-migrations.sh ;;
  go) go_all ;;
  python) python_all ;;
  web) web_all ;;
  integration) integration ;;
  all)
    go_all
    python_all
    web_all
    if [[ "$WITH_INTEGRATION" == "1" ]]; then integration; fi
    ;;
  *) echo "用法: $0 [go-fmt|go|python-test|python|web|migration|integration|all]" >&2; exit 2 ;;
esac
