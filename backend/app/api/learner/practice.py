"""Daily practice: classes, answers, reviews, mistakes, homework, journal, Library."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession
from app.llm.deps import Llm
from app.llm.types import LLMError
from app.models import JournalEntry
from app.models.enums import HomeworkStatus
from app.services import class_prep, gate, lessons, practice, tutor
from app.services.courses import ai_unavailable, get_owned_course

router = APIRouter(prefix="/courses/{course_id}", tags=["practice"])


class AnswerIn(BaseModel):
    response: Any = Field(
        description="Option index, number, true/false for a flashcard, or null for 'I don't know'"
    )
    source: Literal["warm_up", "activity", "check", "review"]
    class_id: uuid.UUID | None = None
    duration_s: int | None = Field(default=None, ge=0, le=36000)


class TutorIn(BaseModel):
    mode: Literal["ask", "teach_back"]
    message: str | None = Field(default=None, max_length=8000)
    new: bool = False


class ExamAnswers(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)
    written: dict[str, str] = Field(default_factory=dict)


class CapstoneIn(BaseModel):
    text: str = Field(min_length=1, max_length=50000)


class HomeworkUpdate(BaseModel):
    status: HomeworkStatus


class JournalIn(BaseModel):
    prompt: str | None = Field(default=None, max_length=1000)
    body: str = Field(min_length=1, max_length=20000)


@router.get("/classes/{class_id}")
def get_class(
    course_id: uuid.UUID, class_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> dict[str, Any]:
    course = get_owned_course(db, user, course_id)
    return lessons.class_view(db, user, course, practice.get_class(db, course, class_id))


@router.post("/classes/{class_id}/prepare")
def prepare_class(
    course_id: uuid.UUID,
    class_id: uuid.UUID,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    llm: Llm,
) -> dict[str, Any]:
    """Have the Author and Examiner prepare this class now (takes a few minutes)."""
    course = get_owned_course(db, user, course_id)
    cls = practice.get_class(db, course, class_id)
    try:
        class_prep.prepare_class(db, llm, request.app.state.settings, cls.id)
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    except class_prep.ContentRejected as e:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"The class content didn't pass its checks after a retry, so nothing was added ({e}).",
        ) from e
    course = get_owned_course(db, user, course_id)
    return lessons.class_view(db, user, course, practice.get_class(db, course, class_id))


@router.post("/classes/{class_id}/complete")
def complete_class(
    course_id: uuid.UUID, class_id: uuid.UUID, request: Request, user: CurrentUser, db: DbSession
) -> dict[str, Any]:
    course = get_owned_course(db, user, course_id)
    cls = practice.get_class(db, course, class_id)
    practice.complete_class(db, request.app.state.settings, user, course, cls)
    return lessons.class_view(db, user, course, cls)


@router.post("/items/{item_id}/answer")
def answer_item(
    course_id: uuid.UUID, item_id: uuid.UUID, body: AnswerIn, user: CurrentUser, db: DbSession
) -> dict[str, Any]:
    course = get_owned_course(db, user, course_id)
    item = practice.get_item(db, course, item_id)
    if body.source != "review" and body.class_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "class_id is required")
    if body.class_id is not None:
        practice.get_class(db, course, body.class_id)
    return practice.answer(
        db, user, item, body.response, body.source, body.class_id, body.duration_s
    )


@router.get("/reviews")
def reviews(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    course = get_owned_course(db, user, course_id)
    ids = practice.due_reviews(db, user, course)
    return {"items": practice.item_views(db, user, ids, "review", None), "due": len(ids)}


@router.get("/mistakes")
def mistakes(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[dict[str, Any]]:
    return practice.mistakes(db, user, get_owned_course(db, user, course_id))


@router.get("/library")
def library(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    return lessons.library_view(db, get_owned_course(db, user, course_id))


@router.patch("/homework/{homework_id}")
def update_homework(
    course_id: uuid.UUID,
    homework_id: uuid.UUID,
    body: HomeworkUpdate,
    user: CurrentUser,
    db: DbSession,
) -> dict[str, Any]:
    course = get_owned_course(db, user, course_id)
    hw = practice.set_homework_status(db, course, homework_id, body.status)
    return {"id": str(hw.id), "status": hw.status.value}


@router.get("/journal")
def journal(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[dict[str, Any]]:
    course = get_owned_course(db, user, course_id)
    rows = db.scalars(
        select(JournalEntry)
        .where(JournalEntry.course_id == course.id)
        .order_by(JournalEntry.created_at.desc())
    ).all()
    return [
        {
            "id": str(e.id),
            "prompt": e.prompt,
            "body": e.body,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


@router.post("/journal", status_code=status.HTTP_201_CREATED)
def add_journal(
    course_id: uuid.UUID, body: JournalIn, user: CurrentUser, db: DbSession
) -> dict[str, Any]:
    course = get_owned_course(db, user, course_id)
    e = practice.add_journal_entry(db, user, course, body.prompt, body.body)
    return {
        "id": str(e.id),
        "prompt": e.prompt,
        "body": e.body,
        "created_at": e.created_at.isoformat(),
    }


@router.get("/classes/{class_id}/tutor")
def get_tutor(
    course_id: uuid.UUID,
    class_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    mode: Literal["ask", "teach_back"] = "ask",
) -> dict[str, Any]:
    course = get_owned_course(db, user, course_id)
    cls = practice.get_class(db, course, class_id)
    return tutor.session_view(tutor.latest_session(db, user, cls, mode), mode)


@router.post("/classes/{class_id}/tutor")
def talk_to_tutor(
    course_id: uuid.UUID,
    class_id: uuid.UUID,
    body: TutorIn,
    user: CurrentUser,
    db: DbSession,
    llm: Llm,
) -> dict[str, Any]:
    """Send a message to the Tutor (or open a teach-back round) and wait for the reply."""
    course = get_owned_course(db, user, course_id)
    cls = practice.get_class(db, course, class_id)
    if body.mode == "ask" and not (body.message or "").strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ask the Tutor something")
    try:
        session = tutor.send(db, llm, user, course, cls, body.mode, body.message, new=body.new)
    except tutor.NotPrepared as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    return tutor.session_view(session, body.mode)


@router.get("/tutor-notes")
def tutor_notes(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[dict[str, Any]]:
    return tutor.course_notes(db, user, get_owned_course(db, user, course_id))


@router.get("/gate")
def get_gate(
    course_id: uuid.UUID, request: Request, user: CurrentUser, db: DbSession
) -> dict[str, Any]:
    return gate.gate_view(db, request.app.state.settings, get_owned_course(db, user, course_id))


@router.post("/gate/exam")
def set_gate_exam(
    course_id: uuid.UUID, request: Request, user: CurrentUser, db: DbSession, llm: Llm
) -> dict[str, Any]:
    """The Examiner sets the exam (only once mastery reaches the threshold)."""
    settings = request.app.state.settings
    course = get_owned_course(db, user, course_id)
    try:
        gate.set_exam(db, llm, settings, course)
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    return gate.gate_view(db, settings, get_owned_course(db, user, course_id))


@router.post("/gate/exam/answers")
def sit_gate_exam(
    course_id: uuid.UUID,
    body: ExamAnswers,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    llm: Llm,
) -> dict[str, Any]:
    settings = request.app.state.settings
    course = get_owned_course(db, user, course_id)
    try:
        gate.submit_exam(db, llm, settings, course, body.answers, body.written)
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    return gate.gate_view(db, settings, get_owned_course(db, user, course_id))


@router.post("/gate/capstone")
def submit_capstone(
    course_id: uuid.UUID,
    body: CapstoneIn,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    llm: Llm,
) -> dict[str, Any]:
    settings = request.app.state.settings
    course = get_owned_course(db, user, course_id)
    try:
        gate.submit_capstone(db, llm, settings, course, body.text)
    except LLMError as e:
        db.rollback()
        raise ai_unavailable(e) from e
    return gate.gate_view(db, settings, get_owned_course(db, user, course_id))
