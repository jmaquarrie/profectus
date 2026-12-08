from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession
from app.domain.kickoff import KickoffCapture, current_step, missing_fields
from app.llm.deps import Llm
from app.llm.types import LLMError
from app.models import Course
from app.schemas.courses import (
    CourseDetail,
    CourseSummary,
    DiagnosticAnswers,
    KickoffState,
    MessageIn,
)
from app.services import diagnostic as diagnostic_service
from app.services import discovery as discovery_service
from app.services import kickoff as kickoff_service
from app.services.courses import (
    Stage,
    ai_unavailable,
    course_stage,
    get_owned_course,
    latest_diagnostic,
    latest_kickoff,
    latest_topic_map,
    require_stage,
)
from app.services.views import course_extras

router = APIRouter(prefix="/courses", tags=["courses"])


def _detail(db: DbSession, course: Course) -> CourseDetail:
    kickoff = latest_kickoff(db, course.id)
    state = None
    if kickoff is not None:
        capture = KickoffCapture.model_validate(kickoff.captured)
        state = KickoffState(
            status=kickoff.status.value,
            transcript=kickoff.transcript,
            capture=capture.model_dump(mode="json"),
            missing=missing_fields(capture),
            step=current_step(capture),
        )
    return CourseDetail(
        id=course.id,
        title=course.title,
        status=course.status.value,
        stage=course_stage(db, course).value,
        goal=course.goal,
        definition_of_done=course.definition_of_done,
        skill_type=course.skill_type.value if course.skill_type else None,
        settings=course.settings,
        kickoff=state,
        **course_extras(db, course),
    )


@router.get("", response_model=list[CourseSummary])
def list_courses(user: CurrentUser, db: DbSession) -> list[CourseSummary]:
    courses = db.scalars(
        select(Course).where(Course.user_id == user.id).order_by(Course.created_at)
    ).all()
    return [
        CourseSummary(
            id=c.id, title=c.title, status=c.status.value, stage=course_stage(db, c).value
        )
        for c in courses
    ]


@router.post("", response_model=CourseDetail, status_code=status.HTTP_201_CREATED)
def create_course(user: CurrentUser, db: DbSession) -> CourseDetail:
    course, _ = kickoff_service.start_course(db, user)
    return _detail(db, course)


@router.get("/{course_id}", response_model=CourseDetail)
def get_course(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> CourseDetail:
    return _detail(db, get_owned_course(db, user, course_id))


@router.post("/{course_id}/kickoff/messages", response_model=CourseDetail)
def kickoff_message(
    course_id: uuid.UUID, body: MessageIn, user: CurrentUser, db: DbSession, llm: Llm
) -> CourseDetail:
    course = get_owned_course(db, user, course_id)
    require_stage(db, course, Stage.kickoff)
    kickoff = latest_kickoff(db, course.id)
    assert kickoff is not None
    try:
        kickoff_service.send_message(db, llm, course, kickoff, body.content)
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    return _detail(db, course)


@router.post("/{course_id}/kickoff/complete", response_model=CourseDetail)
def kickoff_complete(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> CourseDetail:
    course = get_owned_course(db, user, course_id)
    require_stage(db, course, Stage.kickoff)
    kickoff = latest_kickoff(db, course.id)
    assert kickoff is not None
    kickoff_service.complete_kickoff(db, course, kickoff)
    return _detail(db, course)


@router.post("/{course_id}/discovery", response_model=CourseDetail)
def discovery(course_id: uuid.UUID, user: CurrentUser, db: DbSession, llm: Llm) -> CourseDetail:
    """Research the curriculum (can take minutes; the request waits for Hermes)."""
    course = get_owned_course(db, user, course_id)
    require_stage(db, course, Stage.discovery)
    try:
        discovery_service.run_discovery(db, llm, course)
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    return _detail(db, course)


@router.post("/{course_id}/diagnostic", response_model=CourseDetail)
def start_diagnostic(
    course_id: uuid.UUID, request: Request, user: CurrentUser, db: DbSession, llm: Llm
) -> CourseDetail:
    """Generate the starting-level test (or return the one in progress)."""
    course = get_owned_course(db, user, course_id)
    require_stage(db, course, Stage.diagnostic)
    topic_map = latest_topic_map(db, course.id)
    assert topic_map is not None
    try:
        diagnostic_service.get_or_create(db, llm, request.app.state.settings, course, topic_map)
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    return _detail(db, course)


@router.post("/{course_id}/diagnostic/answers", response_model=CourseDetail)
def answer_diagnostic(
    course_id: uuid.UUID, body: DiagnosticAnswers, user: CurrentUser, db: DbSession
) -> CourseDetail:
    course = get_owned_course(db, user, course_id)
    require_stage(db, course, Stage.diagnostic)
    diag = latest_diagnostic(db, course.id)
    if diag is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Start the diagnostic first")
    diagnostic_service.submit_answers(db, diag, body.answers)
    return _detail(db, course)
