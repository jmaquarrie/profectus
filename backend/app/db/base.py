"""Declarative base and the shared column mixins.

Every table agents can change (directly via promotion of staged drafts) uses
`Versioned`: created_at, updated_at, version, created_by, reason.
Append-only logs use `CreatedStamp` only.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any, ClassVar

import sqlalchemy as sa
from sqlalchemy import MetaData, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

USER = "user"  # created_by value for changes made by the learner (vs an agent name)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {dict[str, Any]: JSONB, list[Any]: JSONB}


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )


def fk(target: str, *, nullable: bool = False, ondelete: str = "CASCADE") -> Mapped[Any]:
    return mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey(target, ondelete=ondelete),
        nullable=nullable,
        index=True,
    )


def str_enum(enum_cls: type[enum.StrEnum], *, name: str | None = None, **kw: Any) -> Mapped[Any]:
    """VARCHAR + CHECK constraint (not a native PG enum, so adding values is easy).

    Pass `name` when a table has two columns of the same enum, so the CHECK
    constraint names stay unique.
    """
    return mapped_column(
        sa.Enum(
            enum_cls,
            native_enum=False,
            create_constraint=True,
            length=32,
            values_callable=lambda e: [m.value for m in e],
            name=name or enum_cls.__name__.lower(),
        ),
        **kw,
    )


def json_col(default: Any = dict, nullable: bool = False) -> Mapped[Any]:
    server = "'[]'::jsonb" if default is list else "'{}'::jsonb"
    return mapped_column(JSONB, default=default, server_default=sa.text(server), nullable=nullable)


class CreatedStamp:
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by: Mapped[str] = mapped_column(sa.String(64), default=USER, server_default=USER)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Versioned(Timestamps):
    version: Mapped[int] = mapped_column(sa.Integer, default=1, server_default="1", nullable=False)
    created_by: Mapped[str] = mapped_column(sa.String(64), default=USER, server_default=USER)
    reason: Mapped[str | None] = mapped_column(sa.Text)
