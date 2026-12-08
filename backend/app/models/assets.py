from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, Versioned, fk, json_col, str_enum, uuid_pk
from app.models.enums import (
    AssetCategory,
    AssetStatus,
    DreyfusLevel,
    HomeworkStatus,
    MaterialKind,
    MaterialProgressStatus,
)


class AssetType(Base, Versioned):
    """Registry of learning-asset types (seeded from docs/ASSET_LIBRARY.md)."""

    __tablename__ = "asset_types"

    key: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(200))
    category: Mapped[AssetCategory] = str_enum(AssetCategory)
    description: Mapped[str] = mapped_column(sa.Text, server_default="")
    generator: Mapped[str | None] = mapped_column(sa.String(200))  # registry key / dotted path
    validator: Mapped[str | None] = mapped_column(sa.String(200))
    generated_by_code: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.false())
    is_ai_invented: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.false())
    enabled: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.true())


class Asset(Base, Versioned):
    __tablename__ = "assets"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    topic_id: Mapped[uuid.UUID | None] = fk("topics.id", nullable=True, ondelete="SET NULL")
    asset_type_key: Mapped[str] = mapped_column(
        sa.ForeignKey("asset_types.key", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(sa.String(300))
    payload: Mapped[dict[str, Any]] = json_col()
    file_ref: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[AssetStatus] = str_enum(AssetStatus, default=AssetStatus.draft)
    reason_added: Mapped[str | None] = mapped_column(sa.Text)
    citations: Mapped[list[Any]] = json_col(list)


class ExternalMaterial(Base, Versioned):
    __tablename__ = "external_materials"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    topic_id: Mapped[uuid.UUID | None] = fk("topics.id", nullable=True, ondelete="SET NULL")
    objective_id: Mapped[uuid.UUID | None] = fk("objectives.id", nullable=True, ondelete="SET NULL")
    kind: Mapped[MaterialKind] = str_enum(MaterialKind)
    title: Mapped[str] = mapped_column(sa.String(500))
    url: Mapped[str | None] = mapped_column(sa.Text)
    embed: Mapped[dict[str, Any]] = json_col()  # provider, start_s, end_s
    level: Mapped[DreyfusLevel | None] = str_enum(DreyfusLevel, nullable=True)
    minutes: Mapped[int | None] = mapped_column(sa.Integer)
    vetted_by: Mapped[str | None] = mapped_column(sa.String(64))
    notes: Mapped[str | None] = mapped_column(sa.Text)


class MaterialProgress(Base, Timestamps):
    __tablename__ = "material_progress"

    id: Mapped[uuid.UUID] = uuid_pk()
    material_id: Mapped[uuid.UUID] = fk("external_materials.id")
    status: Mapped[MaterialProgressStatus] = str_enum(
        MaterialProgressStatus, default=MaterialProgressStatus.not_started
    )
    rating: Mapped[int | None] = mapped_column(sa.SmallInteger)

    __table_args__ = (
        sa.UniqueConstraint("material_id"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )


class Homework(Base, Versioned):
    __tablename__ = "homework"

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = fk("courses.id")
    topic_id: Mapped[uuid.UUID | None] = fk("topics.id", nullable=True, ondelete="SET NULL")
    asset_id: Mapped[uuid.UUID | None] = fk("assets.id", nullable=True, ondelete="SET NULL")
    title: Mapped[str] = mapped_column(sa.String(300))
    due_on: Mapped[date | None] = mapped_column(sa.Date)
    status: Mapped[HomeworkStatus] = str_enum(HomeworkStatus, default=HomeworkStatus.not_started)
    mark: Mapped[float | None] = mapped_column(sa.Float)
    feedback: Mapped[str | None] = mapped_column(sa.Text)
