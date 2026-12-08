from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedStamp, Timestamps, Versioned, fk, json_col, str_enum, uuid_pk
from app.models.enums import (
    BloomLevel,
    ClassStatus,
    CourseStatus,
    DiagnosticStatus,
    DreyfusLevel,
    KickoffStatus,
    MilestoneStatus,
    SkillType,
    SourceKind,
    TopicStatus,
)


class Course(Base, Versioned):
    __tablename__ = "courses"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    title: Mapped[str] = mapped_column(sa.String(300))
    goal: Mapped[str | None] = mapped_column(sa.Text)
    definition_of_done: Mapped[str | None] = mapped_column(sa.Text)
    skill_type: Mapped[SkillType | None] = str_enum(SkillType, nullable=True)
    status: Mapped[CourseStatus] = str_enum(CourseStatus, default=CourseStatus.kickoff)
    # Captured at kickoff: availability, motivation, formats, data_permissions.
    settings: Mapped[dict[str, Any]] = json_col()
    current_milestone_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("milestones.id", use_alter=True, ondelete="SET NULL"), nullable=True
    )


class KickoffSession(Base, Timestamps):
    __tablename__ = "kickoff_sessions"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    transcript: Mapped[list[Any]] = json_col(list)
    captured: Mapped[dict[str, Any]] = json_col()
    status: Mapped[KickoffStatus] = str_enum(KickoffStatus, default=KickoffStatus.in_progress)


class CurriculumSource(Base, Versioned):
    __tablename__ = "curriculum_sources"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    milestone_id: Mapped[uuid.UUID | None] = fk("milestones.id", nullable=True)
    title: Mapped[str] = mapped_column(sa.String(500))
    url: Mapped[str | None] = mapped_column(sa.Text)
    kind: Mapped[SourceKind] = str_enum(SourceKind)
    weight: Mapped[float] = mapped_column(sa.Float, server_default="1")
    why_chosen: Mapped[str | None] = mapped_column(sa.Text)


class Milestone(Base, Versioned):
    __tablename__ = "milestones"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    order: Mapped[int] = mapped_column(sa.Integer)
    title: Mapped[str | None] = mapped_column(sa.String(300))
    level_from: Mapped[DreyfusLevel] = str_enum(DreyfusLevel, name="level_from")
    level_to: Mapped[DreyfusLevel] = str_enum(DreyfusLevel, name="level_to")
    status: Mapped[MilestoneStatus] = str_enum(MilestoneStatus, default=MilestoneStatus.planned)
    forecast_date: Mapped[date | None] = mapped_column(sa.Date)
    mastery_pct: Mapped[float] = mapped_column(sa.Float, server_default="0")

    __table_args__ = (sa.UniqueConstraint("course_id", "order"),)


class Topic(Base, Versioned):
    __tablename__ = "topics"

    id: Mapped[uuid.UUID] = uuid_pk()
    milestone_id: Mapped[uuid.UUID] = fk("milestones.id")
    title: Mapped[str] = mapped_column(sa.String(300))
    order: Mapped[int] = mapped_column(sa.Integer)
    status: Mapped[TopicStatus] = str_enum(TopicStatus, default=TopicStatus.planned)
    source_refs: Mapped[list[Any]] = json_col(list)

    __table_args__ = (sa.UniqueConstraint("milestone_id", "order"),)


class Objective(Base, Versioned):
    __tablename__ = "objectives"

    id: Mapped[uuid.UUID] = uuid_pk()
    topic_id: Mapped[uuid.UUID] = fk("topics.id")
    order: Mapped[int] = mapped_column(sa.Integer, server_default="0")
    statement: Mapped[str] = mapped_column(sa.Text)
    bloom_level: Mapped[BloomLevel] = str_enum(BloomLevel)
    mastery_pct: Mapped[float] = mapped_column(sa.Float, server_default="0")


class CourseClass(Base, Versioned):
    """A class (study session) within a topic. Content lives in ClassVersion."""

    __tablename__ = "classes"

    id: Mapped[uuid.UUID] = uuid_pk()
    topic_id: Mapped[uuid.UUID] = fk("topics.id")
    order: Mapped[int] = mapped_column(sa.Integer)
    title: Mapped[str] = mapped_column(sa.String(300))
    status: Mapped[ClassStatus] = str_enum(ClassStatus, default=ClassStatus.planned)
    scheduled_for: Mapped[date | None] = mapped_column(sa.Date, index=True)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("class_versions.id", use_alter=True, ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (sa.UniqueConstraint("topic_id", "order"),)


class ClassVersion(Base, CreatedStamp):
    """Immutable snapshot of a class's content; a change creates a new row."""

    __tablename__ = "class_versions"

    id: Mapped[uuid.UUID] = uuid_pk()
    class_id: Mapped[uuid.UUID] = fk("classes.id")
    version: Mapped[int] = mapped_column(sa.Integer)
    # warm_up, material, worked_example, activities, check, homework
    content: Mapped[dict[str, Any]] = json_col()
    reason: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (sa.UniqueConstraint("class_id", "version"),)


class Activity(Base, Timestamps):
    __tablename__ = "activities"

    id: Mapped[uuid.UUID] = uuid_pk()
    class_version_id: Mapped[uuid.UUID] = fk("class_versions.id")
    asset_id: Mapped[uuid.UUID] = fk("assets.id")
    order: Mapped[int] = mapped_column(sa.Integer)


class TopicMap(Base, Versioned):
    """Weighted topic map merged (by code) from the curriculum sources."""

    __tablename__ = "topic_maps"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    milestone_id: Mapped[uuid.UUID | None] = fk("milestones.id", nullable=True)
    # [{key, title, summary, weight, agreement, sources: [curriculum_source ids]}]
    topics: Mapped[list[Any]] = json_col(list)


class Diagnostic(Base, Timestamps):
    """Starting-level test. Items hold the answer key: never send them as-is."""

    __tablename__ = "diagnostics"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    topic_map_id: Mapped[uuid.UUID | None] = fk("topic_maps.id", nullable=True)
    status: Mapped[DiagnosticStatus] = str_enum(
        DiagnosticStatus, default=DiagnosticStatus.in_progress
    )
    items: Mapped[list[Any]] = json_col(list)
    answers: Mapped[dict[str, Any]] = json_col()
    # {topic_key: {score, level, answered, correct}}
    results: Mapped[dict[str, Any]] = json_col()
    created_by: Mapped[str] = mapped_column(sa.String(64), server_default="user")
