"""Read models for the course detail view (filled in as later steps land)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import Course


def course_extras(db: Session, course: Course) -> dict[str, Any]:
    return {}
