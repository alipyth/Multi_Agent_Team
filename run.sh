#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

if ! "$PYTHON_BIN" -c "import fastapi, uvicorn, httpx, pydantic" >/dev/null 2>&1; then
  echo "[SETUP] Installing Python dependencies from requirements.txt ..."
  "$PYTHON_BIN" -m pip install -r requirements.txt
fi

if ! "$PYTHON_BIN" -c "import cli2api" >/dev/null 2>&1; then
  echo "[SETUP] Installing CLI_to_API from GitHub (alipyth/CLI_to_API) ..."
  "$PYTHON_BIN" -m pip install "https://github.com/alipyth/CLI_to_API/archive/refs/heads/main.zip" \
    || "$PYTHON_BIN" -m pip install "git+https://github.com/alipyth/CLI_to_API.git"
fi

export CLI2API_TIMEOUT="${CLI2API_TIMEOUT:-3600}"

if ! "$PYTHON_BIN" -c "import socket; s=socket.socket(); exit(0 if s.connect_ex(('127.0.0.1', 8787))==0 else 1)" >/dev/null 2>&1; then
  echo "Starting CLI_to_API on http://127.0.0.1:8787 ..."
  "$PYTHON_BIN" -m cli2api serve --port 8787 &
  CLI2API_PID=$!
  trap 'kill "$CLI2API_PID" 2>/dev/null || true' EXIT
  sleep 2
else
  echo "[OK] CLI_to_API is already running on http://127.0.0.1:8787"
fi

echo "Starting Cursor Multi-Agent Studio on http://127.0.0.1:8020 ..."
if command -v open >/dev/null 2>&1; then
  (sleep 2 && open "http://localhost:8020") &
elif command -v xdg-open >/dev/null 2>&1; then
  (sleep 2 && xdg-open "http://localhost:8020") &
fi

exec "$PYTHON_BIN" -m uvicorn server:app --host 127.0.0.1 --port 8020
