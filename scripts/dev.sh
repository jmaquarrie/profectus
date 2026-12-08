#!/usr/bin/env bash
# Start the API and the web dev server together; Ctrl-C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."

(cd backend && uv run alembic upgrade head)

trap 'kill 0' EXIT INT TERM
(cd backend && uv run uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000) &
(cd web && npm run dev) &
wait
