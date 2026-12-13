# Build plan

Build the core learning loop first; add background agents once it feels right; commodity outputs (slides, audio) last.

## Phase 0 — Foundation (start here)

Goal: a running skeleton with the data model, LLM plumbing and app shell in place, with no subject content.

Tasks
1. Repo scaffold per `ARCHITECTURE.md` (backend, web, deploy, dev scripts). No Docker.
2. Backend app factory, settings (model tiers, mastery threshold, generation window size), health endpoint, structured logging.
3. Postgres 16 + pgvector installed natively (script for Debian); SQLAlchemy models and Alembic migration for the first-cut data model.
4. Single-user auth for the web app (simple session login) and per-agent API tokens with scopes.
5. `app/llm/` provider interface + Hermes implementation (OpenAI-compatible API server, synchronous); prompt templates as files; structured (JSON) outputs validated with Pydantic; token/cost logging.
6. Asset-type registry table seeded from `docs/ASSET_LIBRARY.md`, with a stub generator/validator interface per type.
7. Changelog + versioning helpers used by every write path.
8. Agent API router with stubbed endpoints from the table in `ARCHITECTURE.md` (auth and scopes working; handlers may return 501).
9. Web shell with routes matching the mockups: Today, New course, Class, Skill tree, Library, Journal; placeholder content.
10. Tooling: ruff, mypy (or pyright), pytest, a GitHub Actions (or local) CI script; `deploy/lxc/` with systemd unit templates and an env example.

Acceptance criteria
- With native Postgres running (`scripts/setup-postgres.sh` once), one command (`make dev`) starts api and web locally.
- `alembic upgrade head` creates the full schema on an empty DB.
- `/health` returns OK; an agent token can call a scoped stub endpoint and is refused on an unscoped one.
- A test calls the LLM provider with a fake transport and validates structured output.
- No subject-specific content anywhere in code or seeds.
- Tests and lint pass in CI.

## Phase 1 — Course kickoff and first milestone plan

- Kickoff chat (live Claude) capturing goal, definition of done, skill type, availability/capacity, motivation style, formats, data permissions.
- Curriculum discovery: research syllabi/outlines/textbooks, merge into a weighted topic map, store sources with "why chosen".
- Diagnostic test generated from the topic map; per-topic starting levels.
- Milestone outline: ~30 topics, objectives (Bloom level), ~2 planned classes each, gate exam + capstone brief.
- Success test: Josh creates a first course from scratch and the plan feels right.

Status: built. Kickoff chat (`/api/courses/{id}/kickoff/messages`), discovery
(Scout via Hermes web search, merged into a weighted topic map), a diagnostic of
two questions per topic (key withheld until submission), and an Architect plan
that is staged, checked in code (topic count, objectives, Bloom levels, capacity)
and promoted on acceptance with dated classes, a gate exam, a weekly target and a
changelog entry. Agents can also submit plans via `POST /agent/milestone-plan`.
The success test needs the real Hermes gateway.

## Phase 2 — Daily practice loop
Classes (warm-up, material, worked example, activity, check, homework), quizzes per objective, FSRS reviews, mistakes journal, Today screen, morning email (Coach, simple version).

Status: built. Classes are prepared through Hermes: the Author writes cited
material, a worked example, a practice activity and homework; the Examiner
writes the check from the objectives only. Code checks both (citations,
objectives, formulas), stages them and promotes them. Numbers in worked examples
and numeric questions come from formulas evaluated by code. Answers are marked
by code; wrong answers go to the mistakes journal tagged with their
misconception; every answer schedules an FSRS review; mastery counts Examiner
questions only. Nightly preparation and the morning email run as systemd timers
calling the CLI (procrastinate is still deferred until a job needs a queue).
Not yet: rescheduling missed classes (Phase 4), the Auditor (Phase 5).

## Phase 3 — Tutor and Examiner
Live tutor with teach-back mode; Examiner-run gate exam with 85% threshold and capstone marking by rubric.

Status: built. The Tutor sits beside each class (`/api/courses/{id}/classes/{class}/tutor`):
Ask mode answers Socratically from the class material; Teach-back mode plays a curious
newcomer and logs gaps, misconceptions and strengths, which collect in the Journal. The
Tutor sees the material but never the Examiner's check. Missed classes are moved to the
next study days automatically, with one changelog entry and an updated gate forecast.
The gate (`/api/courses/{id}/gate`) unlocks at the mastery threshold: the Examiner sets
the exam from the objectives only (every topic covered, checked by code, one retry),
questions are marked by code, written answers and the capstone are marked criterion by
criterion against a rubric fixed when the exam was set, and totals are computed by code.
Both parts at 85% or above pass the milestone (versioned, in the changelog). A failed exam
can be retaken with a new paper; a capstone can be resubmitted. Building the next milestone
after a pass is Phase 7.

## Phase 4 — Targets, engagement, reflection
Capacity-based weekly plan, engagement tracking, weekly recalibration, journal prompts, periodic check-ins.

## Phase 5 — Nightly pipeline (Hermes)
Scout → Author → Auditor → staging → promotion → changelog → Coach email; rolling generation window.

## Phase 6 — Assets and Library
Asset generators beyond quizzes (spreadsheet exercises, spot-the-error, case studies, annotated filings…), embedded external media (YouTube with timestamps, podcasts), Library page, slides, commute audio.

## Phase 7 — Progression and adaptation
Architect builds the next milestone from the profile; skill tree; real-world challenge track; full adaptation triggers.

## Phase 8 — Breadth
Bring-your-own sources, practitioner personas, calendar booking, learning-in-public write-ups, Home Assistant hooks.
