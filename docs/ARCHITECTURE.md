# Architecture

## Overview

```
          ┌──────────────────────── Proxmox LXC ────────────────────────┐
Browser ──┤ Nginx Proxy Manager → web (static SPA) + api (FastAPI)      │
          │                         │                                   │
          │                         ├── Postgres 16 + pgvector          │
          │                         ├── worker (jobs: TTS, slides,      │
          │                         │   email, FSRS scheduling)         │
          │                         └── agent API  ◄── Hermes agents    │
          └─────────────────────────────────────────────────────────────┘
                                         (Scout, Author, Auditor, Coach,
                                          Analyst, Architect, Examiner…)
```

- **api** — FastAPI app: learner-facing REST API + agent API (separate router, separate auth).
- **web** — single-page app (React + Vite + TypeScript) built to static files and served by the api process.
- **worker** — background job runner using `procrastinate` (Postgres-backed, no extra service), added when a job needs a queue (TTS, slide rendering). Until then, scheduled work (nightly class preparation, the morning email) runs as systemd timers calling the `profectus` CLI.
- **Hermes agents** — external; scheduled by Hermes. They read context and submit drafts only via the agent API.
- **LLM access** — all AI goes through Hermes. `app/llm/` has a provider interface whose implementation calls Hermes' OpenAI-compatible API server (`POST /v1/chat/completions`) synchronously at request time for live features (Tutor, kickoff chat, Examiner marking). Scheduled pipelines run as Hermes scheduled tasks against the agent API. The app never calls the Claude API directly. Each prompt names its role (guide, scout, architect, author, examiner, tutor, coach); each role's requests go to the Hermes agent chosen for it in Settings → AI agents (default `profectus-<role>`, created by `deploy/lxc/hermes-agents.sh`), at `/p/<agent>/v1/...` with that agent's own key. Separate agents keep separate memory and tools, which backs up the Author/Examiner separation of duties.

## Proposed repo layout

```
profectus/
  CLAUDE.md
  docs/  design/
  backend/
    pyproject.toml
    app/
      main.py            # FastAPI app factory
      config.py          # settings (pydantic-settings), model tiers, thresholds
      db/                # engine, session, base, migrations (alembic)
      models/            # SQLAlchemy models
      schemas/           # Pydantic schemas
      api/
        learner/         # routes for the web app
        agent/           # routes for Hermes agents (token auth, scoped)
      domain/            # pure logic: mastery, fsrs, targets, gating, versioning
      llm/               # provider interface, prompt templates, structured output
      assets/            # asset-type registry + generators/validators per type
      jobs/              # worker tasks
    tests/
  web/
    src/
      routes/            # today, kickoff, class, skill-tree, library, journal
      components/
  deploy/
    lxc/                 # systemd units, env example, NPM notes
  scripts/               # dev helpers (native Postgres setup, dev runner)
  Makefile               # make dev / test / lint
```

## Data model (first cut)

Names are suggestions; keep them consistent once chosen.

**Learner**
- `users` — id, name, email, timezone
- `learner_profiles` — user_id, learning preferences (formats, best times), motivation style, permissions (JSON of allowed data sources), patterns noted by Analyst (JSON), version

**Course structure**
- `courses` — user_id, title, goal, definition_of_done, skill_type, status, current_milestone_id
- `kickoff_sessions` — course_id, transcript, captured fields (JSON), status
- `curriculum_sources` — course_id, title, url, kind (syllabus/textbook/course), weight, why_chosen
- `milestones` — course_id, level_from, level_to (Dreyfus), order, status, forecast_date, mastery_pct
- `topics` — milestone_id, title, order, status, source_refs
- `objectives` — topic_id, statement, bloom_level, mastery_pct
- `classes` — topic_id, order, title, status (planned | generating | staged | live | completed | skipped), scheduled_for, current_version_id
- `class_versions` — class_id, version, content (structured JSON: warm-up, material, worked example, activities, check, homework), reason, created_by
- `activities` — class_version_id, asset_id, order

**Assets & materials**
- `asset_types` — key, name, category, description, generator, validator, is_ai_invented, enabled (seeded from `ASSET_LIBRARY.md`)
- `assets` — course_id, topic_id, asset_type_key, title, payload (JSON / file ref), status, version, reason_added, created_by, citations
- `external_materials` — course_id, topic_id, kind (video | book | article | journal | podcast | courseware | web_tool), title, url, embed (provider, start_s, end_s), level, minutes, vetted_by, notes
- `material_progress` — material_id, status (not_started | started | finished | abandoned), rating
- `homework` — course_id, topic_id, asset_id, title, due_on, status, mark, feedback

**Practice & assessment**
- `items` — objective_id, kind (mcq, numeric, short_answer, spreadsheet_cell…), prompt, answer_spec, generated_by_code (bool)
- `attempts` — item_id, user_id, response, correct, score, duration_s, created_at
- `review_cards` — item_id or objective_id, FSRS state (stability, difficulty, due, reps, lapses)
- `mistakes` — attempt_id, misconception_tag, objective_id, resolved_at
- `gate_exams` — milestone_id, items, rubric, capstone_brief, result, marked_by

**Engagement & reflection**
- `engagement_events` — user_id, type (session, audio, material, journal, challenge), minutes, ref, created_at
- `weekly_targets` — course_id, week_start, plan (JSON), actuals (JSON), recalibration_note
- `journal_entries` — course_id, prompt, body, created_at
- `checkins` — course_id, ratings (confidence, enjoyment, pace), answers (JSON), trigger (weekly | topic_assessment)

**Agents & provenance**
- `staging_drafts` — kind, target_ref, payload, submitted_by, status (pending | approved | rejected), audit_report
- `research_logs` — agent, query, sources, tokens, created_at
- `agent_runs` — agent, pipeline, started_at, finished_at, status, cost
- `changelog_entries` — course_id, summary, reason, ref, created_by, created_at
- `documents` / `chunks` — retrieval corpus with `embedding vector(...)`

## Agent API (first cut)

Token-authenticated, one token per agent, each scoped to the endpoints its role needs.

| Endpoint | Used by | Purpose |
| --- | --- | --- |
| `GET /agent/context/next-classes?course_id` | Scout, Author | Next 3–5 classes, objectives, recent mistakes, profile summary |
| `POST /agent/research-log` | Scout | Record queries and sources |
| `POST /agent/drafts` | Author | Submit a draft asset or class version to staging |
| `GET /agent/drafts?status=pending` | Auditor | Drafts awaiting audit |
| `POST /agent/drafts/{id}/audit` | Auditor | Approve/reject with report |
| `POST /agent/profile-updates` | Analyst | Propose learner-profile changes |
| `GET /agent/progress-summary?course_id` | Analyst, Coach, Architect | Mastery, engagement, check-ins, journal |
| `POST /agent/milestone-plan` | Architect | Submit/revise milestone outline (to staging) |
| `POST /agent/emails/morning` | Coach | Submit the morning email content for sending |
| `POST /agent/exams` / `POST /agent/exams/{id}/marks` | Examiner | Set and mark gate exams (objectives only) |

Promotion of approved drafts to live content is done by the app, not by agents.

## Key domain logic (unit-test heavily)

- **Mastery** per objective/topic/milestone from attempts with recency weighting; gate unlocks at 85%.
- **FSRS** scheduling for reviews (use an existing FSRS library).
- **Weekly targets** from capacity; recalibration rules (under → shrink plan or move date; ahead → stretch).
- **Rolling generation window** — keep next N classes staged/live.
- **Adaptation triggers** — struggling, flying, fading retention, check-in/journal signals → insert/skip/reorder classes, each producing a changelog entry.
