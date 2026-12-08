# Learnloop — project guide for Claude Code

Learnloop is a self-hosted AI tutor. A learner describes what they want to learn in a conversation; the app finds the best curriculum, builds a deep, adaptive programme (novice → expert), coaches them daily, and a team of background agents researches and refreshes material overnight.

"Learnloop" is a working name. The owner is Josh (single user to start).

## Read first

- `docs/SPEC.md` — the product spec (source of truth for behaviour)
- `docs/ARCHITECTURE.md` — stack, services, data model, agent API
- `docs/BUILD_PLAN.md` — phased plan with acceptance criteria; work in this order
- `docs/ASSET_LIBRARY.md` — the registry of learning-asset types the app can generate or embed
- `design/` — static HTML mockups of the main screens (reference for layout and content, not pixel-exact)

## Non-negotiable principles

1. **Subject-agnostic.** Never hard-code finance (or any subject) content, topics or prompts. The first real course will be created by using the app from scratch, as a new user would. Finance appears in the docs only as an example.
2. **The app is the single source of truth.** Agents (Hermes, connected to Claude) never touch the database directly; they call the app's agent API.
3. **Separation of duties.** The agent that writes material never grades the learner on it. The Examiner works from objectives only.
4. **Accuracy.** Generated lessons are grounded in cited sources. Any number shown to the learner is computed by code, not by an LLM.
5. **Staging, not live.** Agent output lands in a staging area, is validated, then promoted. Every change is versioned with a reason and shown in a changelog.
6. **Depth.** A milestone is ~30 topics × ~2 classes (≈60 study days). Plan the whole milestone up front; generate full class content a few days ahead; keep adapting.
7. **Privacy.** Real personal data (budget, rental figures, etc.) is used only where the learner granted permission at course kickoff.

## Decisions already made

- Agents run through **Hermes Agent connected to Claude**. Model tiers: light = `claude-haiku-5-5`, mid = `claude-sonnet-5-5`, strong = `claude-opus-5-5` (keep these in config, not code).
- Mastery threshold: **fixed 85% per level**.
- Daily communication: **morning email** summarising progress, next milestones, homework and extra materials.
- Skill tree / rewards: the app's own engine (not shared with any other project).
- Hosting: Proxmox LXC on a home mini PC, behind Nginx Proxy Manager (NPM runs outside Docker).

## Open / to confirm with Josh before building

- How far toward "expert" the tool goes before handing over to formal credentials and real work.
- Frontend framework (proposed: React + Vite + TypeScript). Confirm before scaffolding if unsure.
- Whether the live Tutor/Examiner call the Claude API directly from the app, or route via Hermes (proposed: direct API for live, low-latency features; Hermes for scheduled background pipelines).
- Web search provider for curriculum discovery and the Scout.

## Working conventions

- Python 3.12, `uv` for dependency management, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, pytest.
- Postgres 16 with `pgvector`.
- Keep LLM calls behind a provider interface (`app/llm/`), with prompts stored as versioned template files, never inline strings scattered through code.
- Every table that agents can change has `created_at`, `updated_at`, `version`, `created_by` (user | agent name) and, where relevant, `reason`.
- Small, focused commits. Write tests for domain logic (scheduling, mastery calculation, target recalibration).
- Ask before adding a new major dependency or service.
- British English in user-facing copy.
