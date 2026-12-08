"""Course access and lifecycle stage."""

from __future__ import annotations

import uuid
from enum import StrEnum

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.types import LLMError
from app.models import Course, Diagnostic, KickoffSession, StagingDraft, TopicMap, User
from app.models.enums import CourseStatus, DiagnosticStatus, DraftKind, DraftStatus, KickoffStatus


class Stage(StrEnum):
    kickoff = "kickoff"  # conversation in progress
    discovery = "discovery"  # kickoff done, no topic map yet
    diagnostic = "diagnostic"  # topic map ready, diagnostic not finished
    plan = "plan"  # diagnostic done, no milestone plan awaiting review
    review = "review"  # plan staged and validated, waiting for the learner
    active = "active"  # plan accepted


def get_owned_course(db: Session, user: User, course_id: uuid.UUID) -> Course:
    course = db.get(Course, course_id)
    if course is None or course.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found")
    return course


def latest_kickoff(db: Session, course_id: uuid.UUID) -> KickoffSession | None:
    return db.scalar(
        select(KickoffSession)
        .where(KickoffSession.course_id == course_id)
        .order_by(KickoffSession.created_at.desc())
        .limit(1)
    )


def latest_topic_map(db: Session, course_id: uuid.UUID) -> TopicMap | None:
    return db.scalar(
        select(TopicMap)
        .where(TopicMap.course_id == course_id)
        .order_by(TopicMap.created_at.desc())
        .limit(1)
    )


def latest_diagnostic(db: Session, course_id: uuid.UUID) -> Diagnostic | None:
    return db.scalar(
        select(Diagnostic)
        .where(Diagnostic.course_id == course_id)
        .order_by(Diagnostic.created_at.desc())
        .limit(1)
    )


def pending_plan(db: Session, course_id: uuid.UUID) -> StagingDraft | None:
    """The newest milestone plan awaiting the learner (validated, not yet promoted)."""
    return db.scalar(
        select(StagingDraft)
        .where(
            StagingDraft.course_id == course_id,
            StagingDraft.kind == DraftKind.milestone_plan,
            StagingDraft.status == DraftStatus.approved,
        )
        .order_by(StagingDraft.created_at.desc())
        .limit(1)
    )


def course_stage(db: Session, course: Course) -> Stage:
    if course.status in (CourseStatus.active, CourseStatus.completed, CourseStatus.paused):
        return Stage.active
    kickoff = latest_kickoff(db, course.id)
    if kickoff is None or kickoff.status != KickoffStatus.completed:
        return Stage.kickoff
    if latest_topic_map(db, course.id) is None:
        return Stage.discovery
    diag = latest_diagnostic(db, course.id)
    if diag is None or diag.status != DiagnosticStatus.completed:
        return Stage.diagnostic
    if pending_plan(db, course.id) is None:
        return Stage.plan
    return Stage.review


def require_stage(db: Session, course: Course, *allowed: Stage) -> Stage:
    stage = course_stage(db, course)
    if stage not in allowed:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This step isn't available yet: the course is at the '{stage.value}' stage.",
        )
    return stage


def ai_unavailable(err: LLMError) -> HTTPException:
    return HTTPException(
        status.HTTP_502_BAD_GATEWAY,
        f"The AI service didn't respond properly, so nothing was changed. ({err})",
    )
