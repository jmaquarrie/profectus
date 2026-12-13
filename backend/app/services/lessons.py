"""Read models for the class page, Today and the Library."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    ClassVersion,
    Course,
    CourseClass,
    CurriculumSource,
    Homework,
    Milestone,
    Topic,
    User,
    WeeklyTarget,
)
from app.models.enums import ClassStatus, HomeworkStatus
from app.services import practice
from app.services.class_prep import upcoming_classes


def _ids(values: list[str]) -> list[uuid.UUID]:
    return [uuid.UUID(v) for v in values]


def class_summary(cls: CourseClass, topic: Topic) -> dict[str, Any]:
    return {
        "id": str(cls.id),
        "title": cls.title,
        "topic": topic.title,
        "topic_order": topic.order,
        "order": cls.order,
        "status": cls.status.value,
        "prepared": cls.current_version_id is not None,
        "scheduled_for": cls.scheduled_for.isoformat() if cls.scheduled_for else None,
    }


def class_view(db: Session, user: User, course: Course, cls: CourseClass) -> dict[str, Any]:
    topic = db.get_one(Topic, cls.topic_id)
    out: dict[str, Any] = {**class_summary(cls, topic), "content": None}
    siblings = db.scalars(
        select(CourseClass.id).where(CourseClass.topic_id == topic.id).order_by(CourseClass.order)
    ).all()
    out["class_count"] = len(siblings)
    if cls.current_version_id is None:
        return out
    version = db.get_one(ClassVersion, cls.current_version_id)
    c = version.content
    out["version"] = version.version
    out["content"] = {
        "summary": c["summary"],
        "sources": c["sources"],
        "sections": c["sections"],
        "worked_example": c.get("worked_example"),
        "warm_up": practice.item_views(
            db, user, practice.warm_up(db, user, course, cls), "warm_up", cls.id
        ),
        "activity": {
            **{k: c["activity"][k] for k in ("asset_type_key", "title", "instructions")},
            "items": practice.item_views(
                db, user, _ids(c["activity"]["item_ids"]), "activity", cls.id
            ),
        },
        "check": practice.item_views(db, user, _ids(c["check"]["item_ids"]), "check", cls.id),
        "homework": c.get("homework"),
    }
    return out


def homework_list(db: Session, course: Course, *, open_only: bool = False) -> list[dict[str, Any]]:
    q = select(Homework).where(Homework.course_id == course.id)
    if open_only:
        q = q.where(Homework.status.in_([HomeworkStatus.not_started, HomeworkStatus.in_progress]))
    rows = db.scalars(q.order_by(Homework.due_on, Homework.created_at)).all()
    return [
        {
            "id": str(h.id),
            "title": h.title,
            "due_on": h.due_on.isoformat() if h.due_on else None,
            "status": h.status.value,
        }
        for h in rows
    ]


def today_view(db: Session, user: User, course: Course) -> dict[str, Any] | None:
    """What the learner should do today: next class, reviews, homework, weekly progress."""
    if course.current_milestone_id is None:
        return None
    upcoming = upcoming_classes(db, course.id, 4)
    topics = {
        t.id: t
        for t in db.scalars(select(Topic).where(Topic.id.in_([c.topic_id for c in upcoming])))
    }
    week = db.scalars(
        select(WeeklyTarget)
        .where(WeeklyTarget.course_id == course.id)
        .order_by(WeeklyTarget.week_start.desc())
        .limit(1)
    ).first()
    plan = week.plan if week else {}
    return {
        "next_class": class_summary(upcoming[0], topics[upcoming[0].topic_id])
        if upcoming
        else None,
        "upcoming": [class_summary(c, topics[c.topic_id]) for c in upcoming],
        "reviews_due": practice.due_review_count(db, user, course),
        "homework": homework_list(db, course, open_only=True),
        "week": {
            "sessions_done": practice.sessions_this_week(db, user, course),
            "sessions_target": int(plan.get("sessions") or 0),
            "minutes_per_session": int(plan.get("minutes_per_session") or 0),
        },
        "completed_classes": int(
            db.scalar(
                select(func.count(CourseClass.id))
                .join(Topic, Topic.id == CourseClass.topic_id)
                .where(
                    Topic.milestone_id == course.current_milestone_id,
                    CourseClass.status == ClassStatus.completed,
                )
            )
            or 0
        ),
    }


def library_view(db: Session, course: Course) -> dict[str, Any]:
    sources = db.scalars(
        select(CurriculumSource)
        .where(CurriculumSource.course_id == course.id)
        .order_by(CurriculumSource.weight.desc())
    ).all()
    # Sources the Author cited in prepared classes, newest first.
    cited: dict[str, dict[str, Any]] = {}
    rows = db.execute(
        select(ClassVersion.content, CourseClass.title)
        .join(CourseClass, CourseClass.current_version_id == ClassVersion.id)
        .join(Topic, Topic.id == CourseClass.topic_id)
        .join(Milestone, Milestone.id == Topic.milestone_id)
        .where(Milestone.course_id == course.id)
        .order_by(ClassVersion.created_at.desc())
    ).all()
    for content, title in rows:
        for s in content.get("sources", []):
            entry = cited.setdefault(s["url"], {**s, "classes": []})
            entry["classes"].append(title)
    return {
        "curriculum": [
            {
                "id": str(s.id),
                "title": s.title,
                "url": s.url,
                "kind": s.kind.value,
                "why_chosen": s.why_chosen,
            }
            for s in sources
        ],
        "cited": list(cited.values()),
        "homework": homework_list(db, course),
    }
