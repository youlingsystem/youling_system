#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -n "${YOULING_NANOBOT_ROOT:-}" ]]; then
  NANOBOT_ROOT="$YOULING_NANOBOT_ROOT"
else
  NANOBOT_ROOT=""
  while IFS= read -r candidate; do
    if [[ -f "$candidate/pyproject.toml" && -d "$candidate/nanobot" ]]; then
      NANOBOT_ROOT="$candidate"
      break
    fi
  done < <(
    printf '%s\n' \
      "$SCRIPT_DIR/.." \
      "$SCRIPT_DIR/../youlingbot" \
      "/home/zhiyouling/youlingbot"
  )

  if [[ -z "$NANOBOT_ROOT" ]]; then
    NANOBOT_ROOT="$SCRIPT_DIR/.."
  fi
fi

NANOBOT_PYTHON="${YOULING_NANOBOT_PYTHON:-$NANOBOT_ROOT/.venv/bin/python}"
APP_PYTHON="${YOULING_APP_PYTHON:-$NANOBOT_PYTHON}"

export YOULING_CHAT_BACKEND="${YOULING_CHAT_BACKEND:-nanobot}"
export YOULING_NANOBOT_ROOT="$NANOBOT_ROOT"
export YOULING_NANOBOT_PYTHON="$NANOBOT_PYTHON"
export YOULING_NANOBOT_WORKSPACE="${YOULING_NANOBOT_WORKSPACE:-$SCRIPT_DIR}"
export YOULING_APP_HOST="${YOULING_APP_HOST:-0.0.0.0}"
export YOULING_APP_PORT="${YOULING_APP_PORT:-5001}"
export YOULING_APP_DEBUG="${YOULING_APP_DEBUG:-0}"

if [[ ! -x "$YOULING_NANOBOT_PYTHON" ]]; then
  echo "未找到 nanobot 虚拟环境解释器: $YOULING_NANOBOT_PYTHON" >&2
  echo "请先在 nanobot 目录准备好 .venv，或手动设置 YOULING_NANOBOT_PYTHON。" >&2
  exit 1
fi

exec "$APP_PYTHON" "$SCRIPT_DIR/app_integrated.py"
