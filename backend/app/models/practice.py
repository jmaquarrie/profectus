from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    Base,
    CreatedStamp,
    Timestamps,
    Versioned,
    fk,
    json_col,
    str_enum,
    uuid_pk,
)
from app.models.enums import GateExamStatus


class Item(Base, Versioned):
    """A practice/assessment item tied to one objective."""

    __tablename__ = "items"

    id: Mapped[uuid.UUID] = uuid_pk()
    objective_id: Mapped[uuid.UUID] = fk("objectives.id")
    asset_id: Mapped[uuid.UUID | None] = fk("assets.id", nullable=True, ondelete="SET NULL")
    kind: Mapped[str] = mapped_column(sa.String(32))  # mcq, numeric, short_answer, ... (open set)
    prompt: Mapped[str] = mapped_column(sa.Text)
    answer_spec: Mapped[dict[str, Any]] = json_col()
    generated_by_code: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.false())


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[uuid.UUID] = uuid_pk()
    item_id: Mapped[uuid.UUID] = fk("items.id")
    user_id: Mapped[uuid.UUID] = fk("users.id")
    response: Mapped[dict[str, Any]] = json_col()
    correct: Mapped[bool | None] = mapped_column(sa.Boolean)
    score: Mapped[float | None] = mapped_column(sa.Float)
    duration_s: Mapped[int | None] = mapped_column(sa.Integer)
    # where it was answered: warm_up | activity | check | review
    source: Mapped[str | None] = mapped_column(sa.String(16))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), index=True
    )


class ReviewCard(Base, Timestamps):
    """FSRS state for one item or one objective."""

    __tablename__ = "review_cards"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    item_id: Mapped[uuid.UUID | None] = fk("items.id", nullable=True)
    objective_id: Mapped[uuid.UUID | None] = fk("objectives.id", nullable=True)
    state: Mapped[str] = mapped_column(sa.String(16), server_default="new")
    stability: Mapped[float | None] = mapped_column(sa.Float)
    difficulty: Mapped[float | None] = mapped_column(sa.Float)
    due: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), index=True)
    last_review: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    reps: Mapped[int] = mapped_column(sa.Integer, server_default="0")
    lapses: Mapped[int] = mapped_column(sa.Integer, server_default="0")

    __table_args__ = (
        sa.CheckConstraint(
            "(item_id IS NULL) <> (objective_id IS NULL)", name="exactly_one_target"
        ),
        sa.UniqueConstraint("user_id", "item_id"),
    )


class Mistake(Base, CreatedStamp):
    __tablename__ = "mistakes"

    id: Mapped[uuid.UUID] = uuid_pk()
    attempt_id: Mapped[uuid.UUID] = fk("attempts.id")
    objective_id: Mapped[uuid.UUID] = fk("objectives.id")
    misconception_tag: Mapped[str | None] = mapped_column(sa.String(200), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class GateExam(Base, Versioned):
    """Set and marked by the Examiner from objectives only."""

    __tablename__ = "gate_exams"

    id: Mapped[uuid.UUID] = uuid_pk()
    milestone_id: Mapped[uuid.UUID] = fk("milestones.id")
    status: Mapped[GateExamStatus] = str_enum(GateExamStatus, default=GateExamStatus.draft)
    items: Mapped[list[Any]] = json_col(list)
    rubric: Mapped[dict[str, Any]] = json_col()
    capstone_brief: Mapped[str | None] = mapped_column(sa.Text)
    result: Mapped[dict[str, Any] | None] = mapped_column(sa.dialects.postgresql.JSONB)
    marked_by: Mapped[str | None] = mapped_column(sa.String(64))
