from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, Versioned, fk, json_col, uuid_pk


class User(Base, Timestamps):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(sa.String(200))
    email: Mapped[str] = mapped_column(sa.String(320), unique=True)
    timezone: Mapped[str] = mapped_column(sa.String(64), server_default="Europe/London")
    password_hash: Mapped[str | None] = mapped_column(sa.String(255))
    is_active: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.true())


class LearnerProfile(Base, Versioned):
    """Written only by the learner and the Analyst (via staged profile updates)."""

    __tablename__ = "learner_profiles"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    preferences: Mapped[dict[str, Any]] = json_col()  # formats, best times, session length
    motivation_style: Mapped[dict[str, Any]] = json_col()
    permissions: Mapped[dict[str, Any]] = json_col()  # allowed real-data sources
    patterns: Mapped[dict[str, Any]] = json_col()  # noted by the Analyst

    __table_args__ = (sa.UniqueConstraint("user_id"),)
