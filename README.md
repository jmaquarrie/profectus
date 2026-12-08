# Profectus

A self-hosted, subject-agnostic AI tutor. You describe what you want to learn;
Profectus builds a deep, adaptive programme (novice → expert), coaches you
daily, and a team of Hermes agents prepares material overnight.

- Product spec: [`docs/SPEC.md`](docs/SPEC.md) · Architecture: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · Plan: [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md)
- Deploying to a Proxmox LXC, routing AI through Hermes: [`deploy/lxc/README.md`](deploy/lxc/README.md)

## Development (Debian, no Docker)

Prerequisites: [uv](https://docs.astral.sh/uv/), Node 20+, `make`.

```bash
sudo scripts/setup-postgres.sh   # once: Postgres 16 + pgvector, dev and test databases
make install                     # backend (uv) and web (npm) dependencies
cd backend && echo "a long dev password" | uv run profectus create-user --email you@example.com --name "You" --password-stdin && cd ..
make dev                         # migrate, then API on :8000 and web on :5173
```

Open http://localhost:5173 and sign in. AI features need Hermes running
(see the deploy guide); check the route with `cd backend && uv run profectus llm-ping`.

| Command | What it does |
| --- | --- |
| `make dev` | Migrate, then run API (auto-reload) and Vite dev server together |
| `make test` | Backend tests (uses the `profectus_test` database) |
| `make lint` / `make typecheck` | ruff; mypy + `tsc` |
| `make ci` | Everything CI runs |
| `make migrate` | `alembic upgrade head` |

Settings come from `PROFECTUS_*` environment variables or `backend/.env`
(see `backend/app/config.py` and `deploy/lxc/profectus.env.example`).

## Layout

```
backend/   FastAPI app (app/), Alembic migrations, tests
web/       React + Vite + TypeScript SPA
deploy/    LXC install script, systemd units, Hermes + Nginx Proxy Manager notes
scripts/   Postgres setup, dev runner
docs/      Spec, architecture, build plan, asset library
design/    Static HTML mockups (reference only)
```
