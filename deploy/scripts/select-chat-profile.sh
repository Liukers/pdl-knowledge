#!/usr/bin/env bash
set -euo pipefail
case "${PDL_CHAT_PROFILE:-aliyun}" in
  aliyun)
    export PDL_CHAT_VENDOR=aliyun
    export PDL_CHAT_THINKING_MODE=disabled
    ;;
  deepseek)
    if [[ -z "${PDL_DEEPSEEK_API_KEY:-}" ]]; then
      echo "PDL_DEEPSEEK_API_KEY 未配置" >&2
      exit 1
    fi
    export PDL_CHAT_VENDOR=deepseek
    export PDL_CHAT_BASE_URL="${PDL_DEEPSEEK_BASE_URL:-https://api.deepseek.com}"
    export PDL_CHAT_API_KEY="$PDL_DEEPSEEK_API_KEY"
    export PDL_CHAT_MODEL="${PDL_DEEPSEEK_MODEL:-deepseek-flash}"
    export PDL_CHAT_THINKING_MODE=disabled
    export PDL_CHAT_TEMPERATURE=""
    ;;
  *)
    echo "不支持的 PDL_CHAT_PROFILE" >&2
    exit 1
    ;;
esac
