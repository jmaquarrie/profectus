from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, Versioned, fk, json_col, str_enum, uuid_pk
from app.models.enums import CheckinTrigger, EngagementType


class EngagementEvent(Base):
    __tablename__ = "engagement_events"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    course_id: Mapped[uuid.UUID | None] = fk("courses.id", nullable=True)
    type: Mapped[EngagementType] = str_enum(EngagementType)
    minutes: Mapped[float] = mapped_column(sa.Float, server_default="0")
    ref: Mapped[str | None] = mapped_column(sa.String(200))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), index=True
    )


class WeeklyTarget(Base, Versioned):
    __tablename__ = "weekly_targets"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    week_start: Mapped[date] = mapped_column(sa.Date)
    plan: Mapped[dict[str, Any]] = json_col()
    actuals: Mapped[dict[str, Any]] = json_col()
    recalibration_note: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (sa.UniqueConstraint("course_id", "week_start"),)


class JournalEntry(Base, Timestamps):
    __tablename__ = "journal_entries"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    prompt: Mapped[str | None] = mapped_column(sa.Text)
    body: Mapped[str] = mapped_column(sa.Text)


class Checkin(Base, Timestamps):
    __tablename__ = "checkins"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    trigger: Mapped[CheckinTrigger] = str_enum(CheckinTrigger)
    ratings: Mapped[dict[str, Any]] = json_col()  # confidence, enjoyment, pace
    answers: Mapped[dict[str, Any]] = json_col()


class OutboundEmail(Base, Timestamps):
    """One row per email sent (or attempted); also stops a second send the same day."""

    __tablename__ = "outbound_emails"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    kind: Mapped[str] = mapped_column(sa.String(32))  # morning
    for_date: Mapped[date] = mapped_column(sa.Date)
    subject: Mapped[str] = mapped_column(sa.String(300))
    body: Mapped[str] = mapped_column(sa.Text)
    status: Mapped[str] = mapped_column(sa.String(16))  # sent | failed | dry_run
    error: Mapped[str | None] = mapped_column(sa.Text)
    created_by: Mapped[str] = mapped_column(sa.String(64), server_default="system")

    __table_args__ = (sa.UniqueConstraint("user_id", "kind", "for_date"),)


class TutorSession(Base, Timestamps):
    """A conversation with the Tutor about one class: 'ask' or 'teach_back'."""

    __tablename__ = "tutor_sessions"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    class_id: Mapped[uuid.UUID | None] = fk("classes.id", nullable=True)
    mode: Mapped[str] = mapped_column(sa.String(16))
    transcript: Mapped[list[Any]] = json_col(list)
    # What the Tutor noticed (gaps, misconceptions, strengths), for the learner profile.
    notes: Mapped[list[Any]] = json_col(list)
