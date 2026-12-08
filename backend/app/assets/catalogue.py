"""The built-in asset types: source of truth for the registry and the DB seed.

Mirrors docs/ASSET_LIBRARY.md, worded subject-agnostically. `generated_by_code`
means numbers/answers must be computed by code (the LLM writes wording only).
`requires_citations` types are rejected by the validator without sources.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import AssetCategory as C


@dataclass(frozen=True)
class AssetTypeDef:
    key: str
    name: str
    category: C
    description: str
    generated_by_code: bool = False
    requires_citations: bool = False


CATALOGUE: tuple[AssetTypeDef, ...] = (
    AssetTypeDef("lesson_text", "Lesson text", C.core, "Cited, retrieval-grounded explanation", requires_citations=True),
    AssetTypeDef("slides", "Slide deck", C.core, "Generated from lesson markdown (Marp/Slidev)"),
    AssetTypeDef("quiz_mcq", "Multiple-choice quiz", C.assessment, "Per objective, with feedback"),
    AssetTypeDef("flashcards", "Flashcards", C.assessment, "Feed FSRS reviews"),
    AssetTypeDef("worked_example", "Step-by-step worked example", C.practice, "Reveal one step at a time"),
    AssetTypeDef("numeric_problem", "Numeric problem", C.practice, "Answers computed from code templates", generated_by_code=True),
    AssetTypeDef("spreadsheet_exercise", "Spreadsheet exercise", C.practice, "Auto-checked cells, downloadable .xlsx", generated_by_code=True),
    AssetTypeDef("calculator_sim", "Calculator / what-if simulator", C.practice, "Sliders, sensitivity", generated_by_code=True),
    AssetTypeDef("spot_the_error", "Spot the error", C.practice, "Planted mistakes, hints cost points"),
    AssetTypeDef("branching_case", "Branching case study", C.practice, "Decisions with consequences, live dashboard, debrief"),
    AssetTypeDef("code_notebook", "Code notebook", C.practice, "Jupyter-style"),
    AssetTypeDef("teach_back", "Teach-back session", C.practice, "Learner explains to a \"confused student\" AI"),
    AssetTypeDef("concept_map", "Concept map / flow diagram", C.visual, "How ideas or steps connect"),
    AssetTypeDef("data_chart", "Chart from real data", C.visual, "Figures computed by code from cited data", generated_by_code=True, requires_citations=True),
    AssetTypeDef("annotated_document", "Annotated real document", C.visual, "A real primary-source document with highlights and margin notes", requires_citations=True),
    AssetTypeDef("animated_explainer", "Short animated explainer", C.visual, "e.g. rendered with Manim"),
    AssetTypeDef("cheat_sheet", "Cheat sheet / reference card", C.visual, "Printable"),
    AssetTypeDef("mock_exam", "Mock exam + mark scheme", C.assessment, "Practice under exam conditions"),
    AssetTypeDef("rubric_writing", "Written task with rubric", C.assessment, "Marked by the Examiner"),
    AssetTypeDef("summary", "Book / paper summary", C.reading, "Condensed, cited summary of a source", requires_citations=True),
    AssetTypeDef("glossary", "Personal glossary", C.reading, "Grows over the course"),
    AssetTypeDef("workbook", "Printable workbook", C.reading, "PDF"),
    AssetTypeDef("audio_commute", "Commute episode", C.audio, "~10 min recap/preview"),
    AssetTypeDef("audio_debate", "Debate episode", C.audio, "Two hosts, opposing views"),
    AssetTypeDef("audio_interview", "Simulated practitioner interview", C.audio, "Role-played expert conversation"),
    AssetTypeDef("audio_flashcards", "Spoken flashcards", C.audio, "Audio retrieval practice"),
    AssetTypeDef("external_video", "Embedded video", C.external, "Start/end timestamps, AI notes, short quiz"),
    AssetTypeDef("external_podcast", "Embedded podcast episode", C.external, "Vetted episode with notes"),
    AssetTypeDef("external_courseware", "Open courseware", C.external, "Vetted open course material"),
    AssetTypeDef("external_web_tool", "Interactive web tool", C.external, "Vetted third-party interactive"),
    AssetTypeDef("reading_recommendation", "Book / journal / article recommendation", C.external, "Tagged by level, minutes, objective"),
    AssetTypeDef("live_data", "Live data exercise", C.real_world, "Work with current real-world data from public sources", requires_citations=True),
    AssetTypeDef("simulated_practice", "Simulated real-world practice", C.real_world, "Risk-free simulation of an ongoing real activity, reviewed by a practitioner persona"),
    AssetTypeDef("own_data_exercise", "Own-data exercise", C.real_world, "Uses the learner's own data; only with permission"),
    AssetTypeDef("real_world_challenge", "Real-world challenge", C.real_world, "Apply / Prove / Show / Use"),
    AssetTypeDef("anki_export", "Anki deck export", C.around, "Export flashcards to Anki"),
    AssetTypeDef("calendar_block", "Calendar study block", C.around, "Only if agreed at kickoff"),
    AssetTypeDef("progress_report", "Monthly progress report", C.around, "Mastery, engagement and next steps"),
    AssetTypeDef("portfolio_item", "Portfolio piece", C.around, "Best work, kept as evidence"),
)  # fmt: skip

BY_KEY: dict[str, AssetTypeDef] = {d.key: d for d in CATALOGUE}
