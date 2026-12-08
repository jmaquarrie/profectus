"""seed asset types

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08 22:30:00

Seeds asset_types from docs/ASSET_LIBRARY.md. The rows are frozen here on
purpose: later catalogue changes ship as new migrations.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# key, name, category, description, generated_by_code
ASSET_TYPES = [
    ('lesson_text', 'Lesson text', 'core', 'Cited, retrieval-grounded explanation', False),
    ('slides', 'Slide deck', 'core', 'Generated from lesson markdown (Marp/Slidev)', False),
    ('quiz_mcq', 'Multiple-choice quiz', 'assessment', 'Per objective, with feedback', False),
    ('flashcards', 'Flashcards', 'assessment', 'Feed FSRS reviews', False),
    ('worked_example', 'Step-by-step worked example', 'practice', 'Reveal one step at a time', False),
    ('numeric_problem', 'Numeric problem', 'practice', 'Answers computed from code templates', True),
    ('spreadsheet_exercise', 'Spreadsheet exercise', 'practice', 'Auto-checked cells, downloadable .xlsx', True),
    ('calculator_sim', 'Calculator / what-if simulator', 'practice', 'Sliders, sensitivity', True),
    ('spot_the_error', 'Spot the error', 'practice', 'Planted mistakes, hints cost points', False),
    ('branching_case', 'Branching case study', 'practice', 'Decisions with consequences, live dashboard, debrief', False),
    ('code_notebook', 'Code notebook', 'practice', 'Jupyter-style', False),
    ('teach_back', 'Teach-back session', 'practice', 'Learner explains to a "confused student" AI', False),
    ('concept_map', 'Concept map / flow diagram', 'visual', 'How ideas or steps connect', False),
    ('data_chart', 'Chart from real data', 'visual', 'Figures computed by code from cited data', True),
    ('annotated_document', 'Annotated real document', 'visual', 'A real primary-source document with highlights and margin notes', False),
    ('animated_explainer', 'Short animated explainer', 'visual', 'e.g. rendered with Manim', False),
    ('cheat_sheet', 'Cheat sheet / reference card', 'visual', 'Printable', False),
    ('mock_exam', 'Mock exam + mark scheme', 'assessment', 'Practice under exam conditions', False),
    ('rubric_writing', 'Written task with rubric', 'assessment', 'Marked by the Examiner', False),
    ('summary', 'Book / paper summary', 'reading', 'Condensed, cited summary of a source', False),
    ('glossary', 'Personal glossary', 'reading', 'Grows over the course', False),
    ('workbook', 'Printable workbook', 'reading', 'PDF', False),
    ('audio_commute', 'Commute episode', 'audio', '~10 min recap/preview', False),
    ('audio_debate', 'Debate episode', 'audio', 'Two hosts, opposing views', False),
    ('audio_interview', 'Simulated practitioner interview', 'audio', 'Role-played expert conversation', False),
    ('audio_flashcards', 'Spoken flashcards', 'audio', 'Audio retrieval practice', False),
    ('external_video', 'Embedded video', 'external', 'Start/end timestamps, AI notes, short quiz', False),
    ('external_podcast', 'Embedded podcast episode', 'external', 'Vetted episode with notes', False),
    ('external_courseware', 'Open courseware', 'external', 'Vetted open course material', False),
    ('external_web_tool', 'Interactive web tool', 'external', 'Vetted third-party interactive', False),
    ('reading_recommendation', 'Book / journal / article recommendation', 'external', 'Tagged by level, minutes, objective', False),
    ('live_data', 'Live data exercise', 'real_world', 'Work with current real-world data from public sources', False),
    ('simulated_practice', 'Simulated real-world practice', 'real_world', 'Risk-free simulation of an ongoing real activity, reviewed by a practitioner persona', False),
    ('own_data_exercise', 'Own-data exercise', 'real_world', "Uses the learner's own data; only with permission", False),
    ('real_world_challenge', 'Real-world challenge', 'real_world', 'Apply / Prove / Show / Use', False),
    ('anki_export', 'Anki deck export', 'around', 'Export flashcards to Anki', False),
    ('calendar_block', 'Calendar study block', 'around', 'Only if agreed at kickoff', False),
    ('progress_report', 'Monthly progress report', 'around', 'Mastery, engagement and next steps', False),
    ('portfolio_item', 'Portfolio piece', 'around', 'Best work, kept as evidence', False),
]  # fmt: skip


def upgrade() -> None:
    table = sa.table(
        "asset_types",
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("category", sa.String),
        sa.column("description", sa.Text),
        sa.column("generator", sa.String),
        sa.column("validator", sa.String),
        sa.column("generated_by_code", sa.Boolean),
        sa.column("created_by", sa.String),
        sa.column("reason", sa.Text),
    )
    op.bulk_insert(
        table,
        [
            {
                "key": key,
                "name": name,
                "category": category,
                "description": description,
                "generator": "stub",
                "validator": "basic",
                "generated_by_code": by_code,
                "created_by": "system",
                "reason": "Seeded from docs/ASSET_LIBRARY.md",
            }
            for key, name, category, description, by_code in ASSET_TYPES
        ],
    )


def downgrade() -> None:
    keys = [row[0] for row in ASSET_TYPES]
    op.execute(sa.text("DELETE FROM asset_types WHERE key = ANY(:keys)").bindparams(keys=keys))
