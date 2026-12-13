from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, json_col


class AppSetting(Base, Timestamps):
    """Install-wide settings changed from the Settings page (e.g. which Hermes agent per role)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(sa.String(100), primary_key=True)
    value: Mapped[dict[str, Any]] = json_col()
    updated_by: Mapped[str] = mapped_column(sa.String(100))
