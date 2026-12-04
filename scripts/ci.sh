#!/usr/bin/env bash
# 质量门禁：lint + 类型检查 + 全部测试 + 覆盖率阈值
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> [1/8] device-backend lint"
(cd device-backend && uv run ruff check src tests)

echo "==> [2/8] device-backend typecheck"
(cd device-backend && uv run mypy src)

echo "==> [3/8] device-backend tests + coverage"
(cd device-backend && uv run pytest \
  --cov=src --cov-branch --cov-report=term-missing \
  --cov-fail-under=80)

echo "==> [4/8] admin-backend lint"
(cd admin-backend && uv run ruff check src tests)

echo "==> [5/8] admin-backend typecheck"
(cd admin-backend && uv run mypy src)

echo "==> [6/8] admin-backend tests + coverage"
(cd admin-backend && uv run pytest \
  --cov=src --cov-branch --cov-report=term-missing \
  --cov-fail-under=80)

echo "==> [7/8] device-frontend typecheck + unit tests"
(cd device-frontend && npm run typecheck && npm run test -- --coverage)

echo "==> [8/8] admin-frontend typecheck + unit tests"
(cd admin-frontend && npm run typecheck && npm run test)

echo "CI OK"
