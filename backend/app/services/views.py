"""Read models for the course detail view."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.diagnostic import public_items
from app.domain.mastery import mean_mastery
from app.models import (
    Course,
    CourseClass,
    CurriculumSource,
    Diagnostic,
    GateExam,
    Milestone,
    Objective,
    StagingDraft,
    Topic,
    TopicMap,
)
from app.models.enums import DiagnosticStatus
from app.services.courses import latest_diagnostic, latest_topic_map, pending_plan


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


def plan_view(draft: StagingDraft) -> dict[str, Any]:
    report = draft.audit_report or {}
    return {
        "draft_id": str(draft.id),
        "level_from": draft.payload["level_from"],
        "level_to": draft.payload["level_to"],
        "plan": draft.payload["plan"],
        "warnings": report.get("warnings", []),
        "preview": report.get("preview", {}),
        "reason": draft.reason,
    }


def milestone_view(db: Session, milestone: Milestone) -> dict[str, Any]:
    topics = db.scalars(
        select(Topic).where(Topic.milestone_id == milestone.id).order_by(Topic.order)
    ).all()
    topic_ids = [t.id for t in topics]
    classes = db.scalars(
        select(CourseClass)
        .where(CourseClass.topic_id.in_(topic_ids))
        .order_by(CourseClass.scheduled_for, CourseClass.order)
    ).all()
    objectives = db.scalars(
        select(Objective).where(Objective.topic_id.in_(topic_ids)).order_by(Objective.order)
    ).all()
    gate = db.scalars(
        select(GateExam)
        .where(GateExam.milestone_id == milestone.id)
        .order_by(GateExam.created_at.desc())
        .limit(1)
    ).first()
    by_topic: dict[uuid.UUID, dict[str, list[Any]]] = {
        t.id: {"objectives": [], "classes": []} for t in topics
    }
    for o in objectives:
        by_topic[o.topic_id]["objectives"].append(
            {
                "id": str(o.id),
                "statement": o.statement,
                "bloom_level": o.bloom_level.value,
                "mastery_pct": o.mastery_pct,
            }
        )
    for c in classes:
        by_topic[c.topic_id]["classes"].append(
            {
                "id": str(c.id),
                "title": c.title,
                "status": c.status.value,
                "prepared": c.current_version_id is not None,
                "scheduled_for": c.scheduled_for.isoformat() if c.scheduled_for else None,
            }
        )
    return {
        "id": str(milestone.id),
        "order": milestone.order,
        "title": milestone.title,
        "level_from": milestone.level_from.value,
        "level_to": milestone.level_to.value,
        "status": milestone.status.value,
        "mastery_pct": milestone.mastery_pct,
        "forecast_date": milestone.forecast_date.isoformat() if milestone.forecast_date else None,
        "capstone_brief": gate.capstone_brief if gate else None,
        "topics": [
            {
                "id": str(t.id),
                "title": t.title,
                "status": t.status.value,
                "mastery_pct": mean_mastery(o["mastery_pct"] for o in by_topic[t.id]["objectives"]),
                **by_topic[t.id],
            }
            for t in topics
        ],
        "classes_total": len(classes),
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
    draft = pending_plan(db, course.id)
    if draft is not None:
        extras["plan"] = plan_view(draft)
    if course.current_milestone_id is not None:
        ms = db.get(Milestone, course.current_milestone_id)
        if ms is not None:
            extras["milestone"] = milestone_view(db, ms)
    return extras
