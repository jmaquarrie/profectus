"""Read models for the course detail view."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Course, CurriculumSource, TopicMap
from app.services.courses import latest_topic_map


def topic_map_view(db: Session, topic_map: TopicMap) -> dict[str, Any]:
    ids = {uuid.UUID(s) for t in topic_map.topics for s in t["sources"]}
    sources = {
        str(s.id): s
        for s in db.scalars(select(CurriculumSource).where(CurriculumSource.id.in_(ids)))
    }
    return {
        "id": str(topic_map.id),
        "topics": [
            {**t, "sources": [str(sid) for sid in t["sources"] if str(sid) in sources]}
            for t in topic_map.topics
        ],
        "sources": [
            {
                "id": sid,
                "title": s.title,
                "url": s.url,
                "kind": s.kind.value,
                "weight": s.weight,
                "why_chosen": s.why_chosen,
            }
            for sid, s in sorted(sources.items(), key=lambda kv: -kv[1].weight)
        ],
    }


def course_extras(db: Session, course: Course) -> dict[str, Any]:
    extras: dict[str, Any] = {}
    tm = latest_topic_map(db, course.id)
    if tm is not None:
        extras["topic_map"] = topic_map_view(db, tm)
    return extras
