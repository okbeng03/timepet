#!/usr/bin/env bash
# 本地开发：同时启动四个服务
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/shared${PYTHONPATH:+:$PYTHONPATH}"

PIDS=()
cleanup() {
  echo
  echo "==> stopping services"
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "==> device-backend :8100"
(cd device-backend && uv run uvicorn app.main:app --host 0.0.0.0 --port 8100 --reload) &
PIDS+=($!)

echo "==> admin-backend :8200"
(cd admin-backend && uv run uvicorn app.main:app --host 0.0.0.0 --port 8200 --reload) &
PIDS+=($!)

echo "==> device-frontend :5173"
(cd device-frontend && npm run dev) &
PIDS+=($!)

echo "==> admin-frontend :5174"
(cd admin-frontend && npm run dev) &
PIDS+=($!)

echo
echo "device UI : http://localhost:5173"
echo "admin  UI : http://localhost:5174"
wait
