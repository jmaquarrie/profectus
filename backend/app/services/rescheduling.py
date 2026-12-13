"""Move missed classes onto the next study days and re-forecast the gate (pure rule in
app.domain.schedule). Runs nightly and whenever the course is opened."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.schedule import forecast_gate_date, reschedule_overdue, sessions_per_class
from app.domain.versioning import apply_change, record_change
from app.models import Course, EngagementEvent, Milestone, User
from app.models.enums import CourseStatus, EngagementType
from app.services.class_prep import upcoming_classes
from app.services.planning import capacity

ACTOR = "system"


def _studied_today(db: Session, user: User, course: Course, today: date) -> bool:
    since = datetime.combine(today, datetime.min.time(), ZoneInfo(user.timezone))
    return bool(
        db.scalar(
            select(func.count(EngagementEvent.id)).where(
                EngagementEvent.course_id == course.id,
                EngagementEvent.type == EngagementType.session,
                EngagementEvent.created_at >= since,
            )
        )
    )


def _span(days: list[date]) -> str:
    first, last = min(days), max(days)
    if first == last:
        return f"{first.day} {first:%b}"
    if first.month == last.month:
        return f"{first.day} to {last.day} {last:%b}"
    return f"{first.day} {first:%b} to {last.day} {last:%b}"


def reschedule_missed(db: Session, settings: Settings, course: Course, today: date) -> int:
    """Returns how many classes moved (0 if nothing was overdue). Commits when it changes."""
    if course.status != CourseStatus.active or course.current_milestone_id is None:
        return 0
    pending = upcoming_classes(db, course.id, 10_000)
    user = db.get_one(User, course.user_id)
    days, minutes = capacity(course)
    new_dates = reschedule_overdue(
        [c.scheduled_for for c in pending],
        today,
        days,
        sessions_per_class(settings.class_minutes, minutes),
        studied_today=_studied_today(db, user, course, today),
    )
    if new_dates is None:
        return 0
    missed = [c.scheduled_for for c in pending if c.scheduled_for and c.scheduled_for < today]
    reason = (
        f"Classes from {_span(missed)} weren't done yet, "
        "so the plan moved along to your next study days"
    )
    moved = 0
    for cls, when in zip(pending, new_dates, strict=True):
        if cls.scheduled_for != when:
            apply_change(db, cls, {"scheduled_for": when}, actor=ACTOR, reason=reason, log=False)
            moved += 1
    milestone = db.get_one(Milestone, course.current_milestone_id)
    old_gate = milestone.forecast_date
    new_gate = forecast_gate_date(new_dates)
    apply_change(db, milestone, {"forecast_date": new_gate}, actor=ACTOR, reason=reason, log=False)
    summary = f"Moved {moved} class{'es' if moved != 1 else ''} to fit missed days"
    if new_gate and old_gate != new_gate:
        summary += f"; gate forecast now {new_gate.day} {new_gate:%b %Y}"
    record_change(
        db,
        summary=summary,
        reason=reason,
        actor=ACTOR,
        ref=f"milestones:{milestone.id}",
        course_id=course.id,
        version=milestone.version,
    )
    db.commit()
    return moved


def reschedule_all(db: Session, settings: Settings) -> int:
    """Nightly: every active course, in its owner's time zone."""
    from app.services.practice import user_today

    total = 0
    for course in db.scalars(select(Course).where(Course.status == CourseStatus.active)).all():
        user = db.get_one(User, course.user_id)
        total += reschedule_missed(db, settings, course, user_today(user))
    return total
