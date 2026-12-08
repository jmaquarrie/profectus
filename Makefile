# Profectus developer commands. Requires: uv, Node 20+, Postgres 16 + pgvector
# running natively (run scripts/setup-postgres.sh once on Debian).

.PHONY: install dev api web migrate test lint typecheck ci build

install:
	cd backend && uv sync
	cd web && npm ci

migrate:
	cd backend && uv run alembic upgrade head

# One command: migrate, then run the API (auto-reload) and the Vite dev server.
dev:
	./scripts/dev.sh

api:
	cd backend && uv run uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000

web:
	cd web && npm run dev

test:
	cd backend && uv run pytest

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .

typecheck:
	cd backend && uv run mypy app
	cd web && npm run typecheck

build:
	cd web && npm run build

ci: lint typecheck test build
