# Prompt to paste into Claude Code

Copy everything below the line into Claude Code, run from the root of an empty repo that contains this package's files.

---

You're starting a new project called Profectus: a self-hosted, subject-agnostic AI tutor. Before writing any code:

1. Read `CLAUDE.md`, then everything in `docs/`, then skim the HTML mockups in `design/`.
2. Summarise back to me in a few bullet points: what we're building, the non-negotiable principles, and what Phase 0 delivers.
3. List any decisions you need from me before starting Phase 0 (the "Open / to confirm" items in `CLAUDE.md` plus anything else you spot), with your recommendation for each. Wait for my answers.

Then build **Phase 0 — Foundation** from `docs/BUILD_PLAN.md`:

- Work through its tasks in order, in small commits with clear messages.
- Keep everything subject-agnostic: no finance (or any subject) content in code, prompts or seeds.
- Write tests for the domain helpers and the agent-token scoping.
- When done, check every Phase 0 acceptance criterion, show me the evidence (commands and output), and propose the first steps for Phase 1.

Ask before adding major dependencies or services not listed in the docs.
