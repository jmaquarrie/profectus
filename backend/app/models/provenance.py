from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.orm import Mapped, mapped_column

from app.config import get_settings
from app.db.base import Base, CreatedStamp, Timestamps, Versioned, fk, json_col, str_enum, uuid_pk
from app.models.enums import DraftKind, DraftStatus, LlmCallStatus, RunStatus


class StagingDraft(Base, Versioned):
    """Agent output awaiting audit and promotion. Agents never write live tables."""

    __tablename__ = "staging_drafts"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID | None] = fk("courses.id", nullable=True)
    kind: Mapped[DraftKind] = str_enum(DraftKind)
    target_ref: Mapped[str | None] = mapped_column(sa.String(200))  # e.g. "class:<uuid>"
    payload: Mapped[dict[str, Any]] = json_col()
    status: Mapped[DraftStatus] = str_enum(DraftStatus, default=DraftStatus.pending, index=True)
    audit_report: Mapped[dict[str, Any] | None] = mapped_column(sa.dialects.postgresql.JSONB)
    audited_by: Mapped[str | None] = mapped_column(sa.String(64))
    audited_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    promoted_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class ResearchLog(Base, CreatedStamp):
    __tablename__ = "research_logs"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID | None] = fk("courses.id", nullable=True)
    agent: Mapped[str] = mapped_column(sa.String(64))
    query: Mapped[str] = mapped_column(sa.Text)
    sources: Mapped[list[Any]] = json_col(list)
    tokens: Mapped[int | None] = mapped_column(sa.Integer)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[uuid.UUID] = uuid_pk()
    agent: Mapped[str] = mapped_column(sa.String(64), index=True)
    pipeline: Mapped[str | None] = mapped_column(sa.String(64))
    started_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    status: Mapped[RunStatus] = str_enum(RunStatus, default=RunStatus.running)
    tokens: Mapped[int | None] = mapped_column(sa.Integer)
    cost_usd: Mapped[float | None] = mapped_column(sa.Numeric(12, 6))


class ChangelogEntry(Base, CreatedStamp):
    """Human-readable record of every change, shown in the UI with its reason."""

    __tablename__ = "changelog_entries"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID | None] = fk("courses.id", nullable=True)
    summary: Mapped[str] = mapped_column(sa.Text)
    reason: Mapped[str] = mapped_column(sa.Text)
    ref: Mapped[str | None] = mapped_column(sa.String(200), index=True)  # "<table>:<id>"
    version: Mapped[int | None] = mapped_column(sa.Integer)


class LlmCall(Base, CreatedStamp):
    """One request to the LLM (via Hermes): tokens, cost estimate, outcome."""

    __tablename__ = "llm_calls"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID | None] = fk("courses.id", nullable=True, ondelete="SET NULL")
    prompt_name: Mapped[str] = mapped_column(sa.String(200), index=True)
    prompt_version: Mapped[str] = mapped_column(sa.String(32))
    tier: Mapped[str] = mapped_column(sa.String(16))
    model: Mapped[str] = mapped_column(sa.String(100))
    provider: Mapped[str] = mapped_column(sa.String(64))
    agent: Mapped[str] = mapped_column(sa.String(100), server_default="default")
    input_tokens: Mapped[int | None] = mapped_column(sa.Integer)
    output_tokens: Mapped[int | None] = mapped_column(sa.Integer)
    cost_usd: Mapped[float | None] = mapped_column(sa.Numeric(12, 6))
    latency_ms: Mapped[int | None] = mapped_column(sa.Integer)
    status: Mapped[LlmCallStatus] = str_enum(LlmCallStatus)
    error: Mapped[str | None] = mapped_column(sa.Text)


class Document(Base, Timestamps):
    """Retrieval corpus: a source document split into embedded chunks."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID | None] = fk("courses.id", nullable=True)
    title: Mapped[str] = mapped_column(sa.String(500))
    url: Mapped[str | None] = mapped_column(sa.Text)
    source_kind: Mapped[str | None] = mapped_column(sa.String(32))
    meta: Mapped[dict[str, Any]] = json_col()


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = fk("documents.id")
    ord: Mapped[int] = mapped_column(sa.Integer)
    text: Mapped[str] = mapped_column(sa.Text)
    embedding: Mapped[Any] = mapped_column(Vector(get_settings().embedding_dim), nullable=True)
    meta: Mapped[dict[str, Any]] = json_col()

    __table_args__ = (
        sa.Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
