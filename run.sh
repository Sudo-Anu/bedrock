#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API_DIR="$ROOT_DIR/apps/api"
WEB_DIR="$ROOT_DIR/apps/web"

API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-5173}"

if [ ! -x "$API_DIR/.venv/bin/python" ]; then
  echo "Creating backend virtual environment..."
  (cd "$API_DIR" && uv venv .venv && uv pip install -r requirements.txt -p .venv/bin/python)
fi

if [ ! -d "$WEB_DIR/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd "$WEB_DIR" && npm install)
fi

cleanup() {
  echo
  echo "Stopping services..."
  if [ -n "${API_PID:-}" ] && kill -0 "$API_PID" 2>/dev/null; then
    kill "$API_PID" 2>/dev/null || true
  fi
  if [ -n "${WEB_PID:-}" ] && kill -0 "$WEB_PID" 2>/dev/null; then
    kill "$WEB_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting backend on http://localhost:$API_PORT ..."
(
  cd "$API_DIR"
  exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" --reload
) &
API_PID=$!

echo "Starting frontend on http://localhost:$WEB_PORT ..."
(
  cd "$WEB_DIR"
  exec npm run dev -- --host 127.0.0.1 --port "$WEB_PORT"
) &
WEB_PID=$!

wait -n "$API_PID" "$WEB_PID"
