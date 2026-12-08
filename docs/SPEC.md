# AI Learning Tool – Product Spec

Exported from the living spec doc, 8 December 2026. Author: Josh.

## Vision

A self-hosted AI tutor that builds a complete, adaptive learning programme for any skill, then coaches me through it from novice to expert. The first course could be something like corporate finance, accounting and investing - but we will generate the first course later by using the tool from scratch as a new user would.

I describe what I want to learn in a conversation. The tool finds the best curriculum, builds lessons, slides, audio, quizzes and real-world challenges for the first milestone, and tracks my progress. At each milestone it uses what it has learned about me to build the next stage. A team of Hermes agents works in the background each day to research, extend and refresh materials before my next lesson.

## Why build it

Content generation is largely solved; the coaching layer is not. NotebookLM and open-source alternatives such as [Open Notebook](https://github.com/badgids/open-notebook) and [PageLM](https://github.com/developGPT/PageLM) turn documents into audio, quizzes and flashcards. They all start from documents I supply.

None of them does the parts that make learning stick:

- builds and sequences a curriculum from my goal
- models what I know, per learning objective, over weeks
- gates progress on objective mastery and adapts each stage
- sets targets around my real availability and checks in daily
- prepares tomorrow's lesson overnight

The build effort goes into that layer. Commodity pieces (text-to-speech, slides, podcast generation) are reused, not rebuilt.

## Course lifecycle

```
Course kickoff → Diagnostic test → Milestone plan → Daily practice ◄── Nightly agents prepare tomorrow's lesson
                                        ▲                │   ▲
                                        │                ▼   │ not yet
                                   Reflection ◄─ pass ─ Gate exam + capstone
                     (next milestone built from updated profile)
```

A failed gate loops back to targeted practice; a pass leads to reflection and a new milestone plan built from the updated learner profile, repeating up to expert.

## Course kickoff

Every course starts with a conversation that sets up everything the course will run on. It captures:

- **Goal:** what I want to learn, why, and what "done" looks like (e.g. read a 10-K confidently vs pass CFA Level I)
- **Starting level:** a short diagnostic test, since my wants and my knowledge differ; levels can differ by topic
- **Skill type:** conceptual, procedural, language, creative or physical, which decides the learning approach and asset mix
- **Availability and capacity:** days per week, minutes per session, when I'm most alert, how busy life is right now
- **Motivation style:** streaks or gentle nudges; whether to book calendar study blocks; journal frequency; whether to keep a public learning log
- **Formats:** preference for audio, reading, video or hands-on work
- **Permissions:** which real data the course may use (budget, rental property figures, homelab)

The outputs are a learner profile, a first milestone plan and a weekly target. All of them can be revisited at any time.

## Learning model

Six established models are combined, each owning a different layer, so they don't conflict.

| Layer | Model | How the tool uses it |
| --- | --- | --- |
| Milestone ladder | Dreyfus model of skill acquisition | Novice → beginner → intermediate → advanced → expert; the kind of learning shifts from rules to judgement |
| Learning objectives | Bloom's taxonomy | Objectives and quiz questions written at the right level: remember, understand, apply, analyse, evaluate, create |
| Progress gates | Mastery learning | No advancing until a set threshold (85%) on objectives, the gate exam and the capstone |
| Lesson structure | Merrill's First Principles / Gagné's Nine Events | Each lesson: real problem, demonstration, practice, application, reflection |
| Practical track | Kolb's experiential cycle / 4C/ID | Realistic whole tasks of rising difficulty; do, reflect, generalise, retry; support fades over time |
| Retention | Retrieval practice + FSRS spaced repetition | Daily reviews scheduled by forgetting curve; interleaved topics |

From advanced level onward, lessons give way to investigations, case studies and critiquing real decisions, because expertise comes from applied judgement.

## Curriculum and materials

The AI finds the curriculum itself, but by research against a rubric, not improvisation.

**Curriculum discovery**

1. Pull professional body syllabi (e.g. CFA, ACCA, ICAEW), university course outlines (e.g. MIT OCW) and top-rated textbooks (e.g. OpenStax).
2. Merge them into one topic map, weighting topics most sources agree on.
3. Show the source behind each topic so I can see why it was chosen.
4. Re-run discovery at every milestone, since the best resources differ by level.

**Recommended materials for my own time**

- Each milestone gets a short curated library: books, journal articles, YouTube videos, podcasts and courses.
- Each item is tagged by level, format, time needed and the objective it supports.
- The Scout agent finds candidates; the Auditor vets them on author credibility, recency, reviews and level fit. I see 3–5 strong picks, not 50 links.
- Picks fit my remaining weekly time and target weak spots.
- I mark items started, finished or abandoned and rate them. Finished items generate a few quiz questions, so they count toward mastery.

## Course depth and continuous adaptation

Each milestone is a substantial programme, not a handful of lessons: roughly 30 topics × 2 classes ≈ 60 study days per milestone, so a full novice-to-expert course runs to several hundred classes.

**Structure**

- Milestone → topics (~30) → classes (~2 per topic, more where needed) → activities within each class
- Each class: retrieval warm-up, new material, worked example, practice activity from the asset library, short check, optional homework
- Topics end with a mini-assessment; the milestone ends with the gate exam and capstone

**Rolling generation**

- The Architect outlines the whole milestone up front: every topic, its objectives and its planned classes, so I can see the full road ahead
- Full class content is generated a few days ahead, not all at once, so it reflects my latest progress and current events
- The nightly pipeline keeps the next 3–5 classes ready and refreshed

**Constant adjustment based on my progress**

- **Struggling:** insert remedial classes, add worked examples, slow the pace, switch format (e.g. more spreadsheet practice, fewer slides)
- **Flying:** compress or skip classes I've already mastered (proved by a quick check), add stretch material
- **Fading retention:** schedule refresher classes for older topics
- **Journal and interests:** expand topics I want more of; reorder where it helps motivation
- **Pace vs capacity:** re-forecast the milestone date weekly

Every change is versioned and shown in the changelog with its reason, so the plan can evolve without losing track of what was planned and why.

## Lessons, assets and practice

**Assets per milestone**

- Lessons written from retrieved, cited sources (RAG over the curriculum textbooks)
- Slides generated from lesson markdown (Marp or Slidev)
- Daily commute audio: a personalised ~10-minute episode reviewing yesterday and previewing today, via local TTS (Kokoro or Piper) or Open Notebook's podcast API
- Quizzes and flashcards per objective
- Numeric problems generated from code templates so answers are always correct; AI writes only the wording
- Real-data exercises where permitted, e.g. a P&L and cash flow statement for my rental property, or my own budget from Actual Budget/YNAB

**Practice techniques**

- **Teach-back (Feynman) mode:** I explain a concept to an AI playing a confused student; it probes gaps and logs misconceptions
- **Mistakes journal:** every wrong answer is tagged by underlying misconception; future quizzes and targeted lessons revisit it
- **Retention checks:** surprise questions from earlier milestones, with decay alerts when something is fading
- **Interleaving:** practice sessions mix topics, and eventually subjects

**Asset library**

The Author draws from a stored library of asset types when building each milestone (full list: `ASSET_LIBRARY.md`). It picks whatever fits the objective, skill type and my preferences, and it may invent new formats it believes will support learning and reinforcement. New formats that work get added to the library.

- **Interactive practice:** spreadsheet exercises with auto-checked cells; calculators and what-if simulators; spot-the-error statements; branching case studies with a live company dashboard; step-by-step worked examples; code notebooks
- **Visual:** concept maps and flow diagrams; charts from real data; annotated real documents (e.g. Companies House or SEC filings with highlights and margin notes); short animated explainers; cheat sheets and formula cards
- **Reading and assessment:** mock exams with mark schemes; written tasks marked against a rubric; book and paper summaries; personal glossary; printable workbooks
- **Audio:** commute episodes; debate episodes; simulated practitioner interviews; spoken flashcards
- **Live data and real world:** Companies House / SEC EDGAR filings; market and economic data; paper-trading portfolio; my own data where permitted
- **Around learning:** Anki deck export; calendar study blocks; monthly progress reports; portfolio of best work

**Embedded external media.** Classes and the Library can embed existing material rather than only generating new assets: YouTube videos (with start/end timestamps for the relevant section, AI-written notes and a short quiz on the key points), podcast episodes, open courseware, and interactive web tools. The Scout finds candidates and the Auditor vets them for accuracy, level and quality before they're embedded; watching or finishing one counts toward engagement and mastery.

**Library page**

Every asset, homework task and additional material lives on one Library page, updated automatically as new items are created overnight or added by the Architect. It shows:

- what's new since my last visit, with the reason each item was added
- homework with due dates and status
- all course assets, filterable by topic, type and status
- additional materials (books, journals, videos, podcasts) with started/finished/rating
- version notes when an existing asset is updated

## Targets and engagement

Targets come from my stated capacity, not a fixed schedule, and adapt weekly.

**Weekly plan**

- Built from availability, e.g. 4 sessions × 30 minutes, daily commute audio, one recommended material per week
- A forecast date for reaching the next milestone at the current pace
- Optional study blocks booked into my personal calendar, only if agreed at kickoff; sessions shrink to fit when I only have 15 minutes
- Optional resources recommended, i.e. relevant books or journals on top of homework

**What is tracked**

- Sessions completed and minutes studied
- Quiz attempts, accuracy and retention per objective
- Audio listened (via the app's own player)
- Materials started, finished and rated
- Journal entries and challenges completed

**Weekly recalibration**

- Consistently under target: shrink the plan or move the milestone date, rather than nag
- Consistently ahead: offer stretch work
- A "busy week coming?" check-in lets me adjust in advance

## Motivation, journal and challenges

**Skill tree.** A visual map of what I've unlocked and what's next, generated dynamically for each course and learning outcome. Rewards are weighted toward retention and passing gates, not just activity or streaks.

**Journal.** Regular prompts on:

- how I feel I'm progressing
- areas I'm unsure about
- what I'd like to learn more about
- what I'm enjoying most
- what's getting in the way

The Analyst feeds answers into my profile and plan, the Coach responds, and entries become the raw material for a weekly learning-in-public write-up.

**Check-ins.** Every course periodically asks for a short check-in (e.g. weekly, and after each topic assessment): a few quick ratings on confidence, enjoyment and pace, plus open questions on how it's going and what I'd like more of. The answers adjust the upcoming classes and appear in the changelog.

**Real-world challenges.** Each milestone has an applied track wherever it makes sense for the course. These count toward passing the gate:

- **Apply it:** analyse a real company's accounts, build a model, write an investment memo
- **Prove it:** a credential matched to the level (e.g. CFI's FMVA early on, CFA Level I later)
- **Show it:** a portfolio piece or blog post
- **Use it:** a task at work, a conversation with a practitioner, joining a community

**Home Assistant (nice to have).** A study-mode scene, a Pomodoro light cue, or a gentle prompt if the day's review isn't done by a set time.

## Agent team

Nine Hermes agents with separate duties: the agent that writes material never grades me on it, and nothing reaches me without an independent check.

| Agent | Job | Cadence | Claude model tier |
| --- | --- | --- | --- |
| Architect | Owns the curriculum map and milestone plans | Weekly + at each gate | Strong |
| Scout | Bounded research: examples, news, sources, material candidates | Nightly | Light |
| Author | Turns objectives and Scout findings into lessons, slides, audio scripts, problems | Nightly | Strong |
| Auditor | Fact-checks the Author, recalculates numbers, rejects anything uncited | Nightly | Strong |
| Tutor | The agent I talk to: Socratic explanations and live Q&A | Live | Strong |
| Examiner | Writes and marks gate exams from objectives only, never sees the Author's material | At each gate | Strong |
| Analyst | Updates my learner profile from quizzes, journal and exams; spots patterns | After sessions + weekly | Mid |
| Coach | Morning email, encouragement, streaks, accountability | Daily | Light |
| Practitioner personas | Sceptical CFO, buy-side analyst, auditor: push back on my work in role-play | Advanced stages | Strong |

Each agent gets a narrow toolset: only the Scout searches the web, and only the Analyst writes to my profile.

## Daily and weekly rhythm

Agents run as fixed pipelines through the app's API, not free conversations with each other.

**Nightly (after my last session)**

1. Scout reads tomorrow's objective, yesterday's mistakes and my profile, then researches within a budget (e.g. max 10 searches, a token cap, an allowlist of trusted sources).
2. Author drafts tomorrow's additions: current real-world examples, extra help on weak spots, the day's investigation task and its source documents, and a check that existing sources are still current.
3. Auditor verifies citations and recalculates numbers.
4. Approved drafts land in a staging area; the app promotes them to live lessons.
5. Coach writes the morning email summarising progress, next milestones, homework and extra materials, with a note such as "Tonight I added X because you struggled with Y. Today's investigation: Z."

**Live:** Tutor sessions, teach-back, practice, and persona role-play at later stages.

**Weekly:** Analyst reviews progress, engagement and journal; Architect adjusts the plan and targets.

**At a gate:** Examiner sets and marks the exam and capstone; then a reflection conversation; then the Architect builds the next milestone from the updated profile.

A changelog in the UI shows what was added overnight and why, so I can reject anything off-base.

## Architecture and stack

The app runs in an LXC on the Proxmox mini PC, behind Nginx Proxy Manager, and is the single source of truth for every agent.

- **Backend:** FastAPI
- **Database:** Postgres (learner profile, curriculum map, objectives, attempts, materials, journal, staging area), with pgvector for retrieval
- **Frontend:** web UI for chat, lessons, skill tree, journal, changelog and progress
- **Agent interface:** an API or MCP server exposing tools such as `get_next_lesson_context`, `submit_draft_asset`, `log_research`, `update_profile` and `record_attempt`; agents never touch the database directly
- **Agents:** Hermes Agent connected to Claude, with its scheduled tasks for the nightly and weekly pipelines
- **Spaced repetition:** an FSRS library
- **Slides:** Marp or Slidev; **audio:** Kokoro or Piper locally, or Open Notebook's API
- **Delivery:** morning email; optional calendar booking via my personal Google Calendar; optional Home Assistant hooks
- **Integrations (with permission):** Actual Budget/YNAB, rental property figures

## Guardrails

- **Accuracy:** lessons grounded in cited sources; every number recalculated by code before it reaches me
- **Independent assessment:** the Examiner never sees teaching material; milestone gates use fixed rubrics, not the AI's opinion
- **Bounded research:** nightly work limited to the current milestone and next lesson, with search and token caps
- **Source discipline:** allowlisted sources; uncited content rejected by the Auditor
- **Staging, not live:** nothing goes into lessons without validation; overnight changes are visible and reversible
- **Cost control:** lighter Claude models for routine roles; the strongest only where accuracy matters
- **Data permissions:** real personal data used only where agreed at kickoff

## MVP build order

Build the core learning loop first; add the background agents once it feels right. Commodity outputs come last. (Detailed, with a Phase 0 foundation step: `BUILD_PLAN.md`.)

1. **Kickoff and first plan:** the course kickoff conversation, diagnostic, learner profile and first milestone plan. Success test: the plan feels right for me.
2. **Daily practice loop:** quizzes per objective, FSRS reviews, mistakes journal, and the Coach's morning email.
3. **Tutor and Examiner:** live Tutor chat with teach-back; Examiner-run gate exam with mastery threshold.
4. **Targets and engagement:** capacity-based weekly plan, tracking, weekly recalibration, journal prompts.
5. **Nightly pipeline:** Scout → Author → Auditor → staging → changelog.
6. **Materials and assets:** recommended materials library, slides, commute audio.
7. **Progression:** Architect building the next milestone from the profile; skill tree; real-world challenge track.
8. **Breadth:** subject-agnostic skill-type detection, bring-your-own sources, practitioner personas, calendar booking, learning-in-public write-ups, Home Assistant hooks.

## Decisions

- **Models:** all agents run through Hermes Agent connected to Claude
- **Mastery threshold:** a fixed 85% per level
- **Daily communication:** an email summarising progress, next milestones, homework and extra materials
- **Skill tree and rewards:** the tool's own engine, separate from the Me:do app

## Open questions

- How far the tool goes toward expert level before handing over to formal credentials and real work
