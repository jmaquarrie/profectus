"""Gather each learner's day, add the Coach's note, send the morning email once a day."""

from __future__ import annotations

import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage

import structlog
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.morning_email import (
    ClassLine,
    CourseDigest,
    HomeworkLine,
    MorningEmail,
    coach_facts,
    compose,
)
from app.llm.client import LLMClient
from app.llm.types import LLMError
from app.models import (
    Attempt,
    ClassVersion,
    Course,
    CourseClass,
    Homework,
    Milestone,
    Mistake,
    Objective,
    OutboundEmail,
    Topic,
    User,
    WeeklyTarget,
)
from app.models.enums import CourseStatus, HomeworkStatus
from app.services import practice
from app.services.class_prep import upcoming_classes

log = structlog.get_logger(__name__)

KIND = "morning"
COACH = "coach"
Sender = Callable[[Settings, str, MorningEmail], None]


def _line(db: Session, cls: CourseClass) -> ClassLine:
    topic = db.get_one(Topic, cls.topic_id)
    return ClassLine(cls.title, topic.title, cls.scheduled_for, cls.current_version_id is not None)


def digest(
    db: Session, settings: Settings, user: User, course: Course, today: date
) -> CourseDigest | None:
    if course.current_milestone_id is None:
        return None
    ms = db.get_one(Milestone, course.current_milestone_id)
    upcoming = upcoming_classes(db, course.id, 4)
    first = upcoming[0] if upcoming else None
    is_today = (
        first is not None and first.scheduled_for is not None and first.scheduled_for <= today
    )
    week = db.scalars(
        select(WeeklyTarget)
        .where(WeeklyTarget.course_id == course.id)
        .order_by(WeeklyTarget.week_start.desc())
        .limit(1)
    ).first()
    homework = db.scalars(
        select(Homework)
        .where(
            Homework.course_id == course.id,
            Homework.status.in_([HomeworkStatus.not_started, HomeworkStatus.in_progress]),
        )
        .order_by(Homework.due_on)
    ).all()
    materials: list[tuple[str, str]] = []
    if first is not None and first.current_version_id is not None:
        content = db.get_one(ClassVersion, first.current_version_id).content
        materials = [(s["title"], s["url"]) for s in content.get("sources", [])[:2]]
    mistakes_open = db.scalar(
        select(func.count(Mistake.id))
        .join(Attempt, Attempt.id == Mistake.attempt_id)
        .join(Objective, Objective.id == Mistake.objective_id)
        .join(Topic, Topic.id == Objective.topic_id)
        .where(
            Attempt.user_id == user.id,
            Topic.milestone_id == ms.id,
            Mistake.resolved_at.is_(None),
        )
    )
    return CourseDigest(
        title=course.title,
        milestone_order=ms.order,
        level_from=ms.level_from.value,
        level_to=ms.level_to.value,
        mastery_pct=ms.mastery_pct,
        threshold=settings.mastery_threshold,
        forecast_date=ms.forecast_date,
        sessions_done=practice.sessions_this_week(db, user, course),
        sessions_target=int((week.plan if week else {}).get("sessions") or 0),
        today_class=_line(db, first) if first is not None and is_today else None,
        next_classes=[_line(db, c) for c in (upcoming[1:] if is_today else upcoming)[:3]],
        reviews_due=practice.due_review_count(db, user, course),
        homework=[HomeworkLine(h.title, h.due_on) for h in homework],
        materials=materials,
        mistakes_open=int(mistakes_open or 0),
    )


def coach_note(
    llm: LLMClient | None, style: str | None, today: date, digests: list[CourseDigest]
) -> str | None:
    """A few warm sentences from the Coach. Optional: None if Hermes isn't available."""
    if llm is None:
        return None
    try:
        note = llm.text(
            "coach/morning",
            variables={"facts": coach_facts(today, digests), "motivation": style},
            actor=COACH,
            max_tokens=400,
        ).strip()
    except LLMError as e:
        log.warning("coach_note_unavailable", error=str(e))
        return None
    return note[:1200] or None


def smtp_send(settings: Settings, to: str, email: MorningEmail) -> None:
    if not settings.smtp_host or not settings.email_from:
        raise RuntimeError("SMTP is not configured (PROFECTUS_SMTP_HOST and PROFECTUS_EMAIL_FROM)")
    msg = EmailMessage()
    msg["From"] = settings.email_from
    msg["To"] = to
    msg["Subject"] = email.subject
    msg.set_content(email.body)
    context = ssl.create_default_context()
    smtp_cls = smtplib.SMTP_SSL if settings.smtp_security == "ssl" else smtplib.SMTP
    kwargs = {"context": context} if settings.smtp_security == "ssl" else {}
    with smtp_cls(settings.smtp_host, settings.smtp_port, timeout=30, **kwargs) as smtp:  # type: ignore[arg-type]
        if settings.smtp_security == "starttls":
            smtp.starttls(context=context)
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(msg)


@dataclass
class Outcome:
    user: str
    status: str  # sent | failed | dry_run | skipped
    subject: str = ""
    body: str = ""
    error: str | None = None


def send_morning_emails(
    db: Session,
    settings: Settings,
    llm: LLMClient | None,
    *,
    today: date | None = None,
    dry_run: bool = False,
    force: bool = False,
    sender: Sender = smtp_send,
) -> list[Outcome]:
    from app.services.rescheduling import reschedule_all

    if today is None:
        reschedule_all(db, settings)  # missed classes move along before we list them
    outcomes: list[Outcome] = []
    users = db.scalars(select(User).where(User.is_active.is_(True))).all()
    for user in users:
        day = today or practice.user_today(user)
        courses = db.scalars(
            select(Course)
            .where(Course.user_id == user.id, Course.status == CourseStatus.active)
            .order_by(Course.created_at)
        ).all()
        digests = [d for c in courses if (d := digest(db, settings, user, c, day)) is not None]
        if not digests:
            continue
        existing = db.scalars(
            select(OutboundEmail).where(
                OutboundEmail.user_id == user.id,
                OutboundEmail.kind == KIND,
                OutboundEmail.for_date == day,
            )
        ).first()
        if existing is not None and existing.status == "sent" and not force and not dry_run:
            outcomes.append(Outcome(user.email, "skipped", existing.subject))
            continue
        style = (courses[0].settings.get("motivation") or {}).get("style")
        note = coach_note(llm, style, day, digests)
        email = compose(user.name, day, digests, note, settings.app_url)
        if dry_run or not settings.smtp_host:
            outcomes.append(Outcome(user.email, "dry_run", email.subject, email.body))
            continue
        status, error = "sent", None
        try:
            sender(settings, user.email, email)
        except Exception as e:  # SMTP and network errors: record and carry on
            status, error = "failed", f"{type(e).__name__}: {e}"
            log.error("morning_email_failed", error=error)
        if existing is not None:
            existing.subject, existing.body, existing.status, existing.error = (
                email.subject, email.body, status, error,
            )  # fmt: skip
        else:
            db.add(
                OutboundEmail(
                    user_id=user.id,
                    kind=KIND,
                    for_date=day,
                    subject=email.subject,
                    body=email.body,
                    status=status,
                    error=error,
                    created_by=COACH,
                )
            )
        try:
            db.commit()
        except IntegrityError:  # another run recorded it at the same moment
            db.rollback()
        outcomes.append(Outcome(user.email, status, email.subject, email.body, error))
    return outcomes
