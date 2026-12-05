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

echo "Starting Cursor Multi-Agent Studio on http://127.0.0.1:8020 ..."
if command -v open >/dev/null 2>&1; then
  (sleep 2 && open "http://localhost:8020") &
elif command -v xdg-open >/dev/null 2>&1; then
  (sleep 2 && xdg-open "http://localhost:8020") &
fi

exec "$PYTHON_BIN" -m uvicorn server:app --host 127.0.0.1 --port 8020
