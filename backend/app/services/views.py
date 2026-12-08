"""Read models for the course detail view."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.diagnostic import public_items
from app.models import Course, CurriculumSource, Diagnostic, TopicMap
from app.models.enums import DiagnosticStatus
from app.services.courses import latest_diagnostic, latest_topic_map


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


def diagnostic_view(diag: Diagnostic, titles: dict[str, str]) -> dict[str, Any]:
    done = diag.status == DiagnosticStatus.completed
    items = diag.items if done else public_items(diag.items)  # answer key only afterwards
    return {
        "id": str(diag.id),
        "status": diag.status.value,
        "items": [
            {**it, "topic_title": titles.get(it["topic_key"], it["topic_key"])} for it in items
        ],
        "answers": diag.answers if done else {},
        "results": [
            {"topic_key": k, "topic_title": titles.get(k, k), **v} for k, v in diag.results.items()
        ],
    }


def course_extras(db: Session, course: Course) -> dict[str, Any]:
    extras: dict[str, Any] = {}
    tm = latest_topic_map(db, course.id)
    if tm is not None:
        extras["topic_map"] = topic_map_view(db, tm)
        diag = latest_diagnostic(db, course.id)
        if diag is not None:
            titles = {t["key"]: t["title"] for t in tm.topics}
            extras["diagnostic"] = diagnostic_view(diag, titles)
    return extras
