"""The Alembic migrations produce exactly the schema the models describe."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect

import app.models  # noqa: F401
from app.db.base import Base


def test_upgrade_head_creates_every_table(engine: Engine) -> None:
    tables = set(inspect(engine).get_table_names())
    assert set(Base.metadata.tables) <= tables
    assert "alembic_version" in tables


def test_no_drift_between_models_and_migrations(engine: Engine) -> None:
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def test_agent_editable_tables_carry_provenance_columns() -> None:
    """CLAUDE.md: tables agents can change have created_at/updated_at/version/created_by."""
    agent_editable = [
        "learner_profiles", "courses", "curriculum_sources", "milestones", "topics",
        "objectives", "classes", "asset_types", "assets", "external_materials",
        "homework", "items", "gate_exams", "weekly_targets", "staging_drafts", "topic_maps",
    ]  # fmt: skip
    for name in agent_editable:
        cols = set(Base.metadata.tables[name].c.keys())
        missing = {"created_at", "updated_at", "version", "created_by", "reason"} - cols
        assert not missing, f"{name} lacks {missing}"
