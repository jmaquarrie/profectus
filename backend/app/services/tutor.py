"""The Tutor: live, synchronous chat about one class, in Ask or Teach-back mode.

The Tutor sees the class material (it teaches it) but never the Examiner's check
questions or their answers, and it grades nothing: it only notes gaps,
misconceptions and strengths for planning.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.client import LLMClient
from app.models import (
    ClassVersion,
    Course,
    CourseClass,
    Milestone,
    Objective,
    Topic,
    TutorSession,
    User,
)

ACTOR = "tutor"
PROMPTS = {"ask": "tutor/ask", "teach_back": "tutor/teach_back"}
HISTORY = 20  # messages sent back to the Tutor each turn
Mode = Literal["ask", "teach_back"]


class TutorNote(BaseModel):
    kind: Literal["gap", "misconception", "strength"]
    note: str = Field(min_length=1, max_length=300)


class TutorReply(BaseModel):
    reply: str = Field(min_length=1, max_length=6000)
    notes: list[TutorNote] = Field(default_factory=list, max_length=5)


class NotPrepared(RuntimeError):
    pass


def latest_session(db: Session, user: User, cls: CourseClass, mode: str) -> TutorSession | None:
    return db.scalars(
        select(TutorSession)
        .where(
            TutorSession.user_id == user.id,
            TutorSession.class_id == cls.id,
            TutorSession.mode == mode,
        )
        .order_by(TutorSession.created_at.desc())
        .limit(1)
    ).first()


def _worked_example_text(we: dict[str, Any] | None) -> str | None:
    if not we:
        return None
    steps = "; ".join(
        s["text"]
        + (f" ({s.get('working') or s['calc']} = {s['display']})" if s.get("display") else "")
        for s in we["steps"]
    )
    return f"{we['title']}. {we['scenario']} Steps: {steps}. Takeaway: {we['takeaway']}"


def class_variables(db: Session, course: Course, cls: CourseClass) -> dict[str, Any]:
    if cls.current_version_id is None:
        raise NotPrepared("This class hasn't been prepared yet")
    content = db.get_one(ClassVersion, cls.current_version_id).content
    topic = db.get_one(Topic, cls.topic_id)
    ms = db.get_one(Milestone, topic.milestone_id)
    objectives = db.scalars(
        select(Objective.statement).where(Objective.topic_id == topic.id).order_by(Objective.order)
    ).all()
    return {
        "level_from": ms.level_from.value,
        "level_to": ms.level_to.value,
        "topic_title": topic.title,
        "class_title": cls.title,
        "objectives": list(objectives),
        "sections": content["sections"],
        "worked_example": _worked_example_text(content.get("worked_example")),
        "sources": content["sources"],
    }


def send(
    db: Session,
    llm: LLMClient,
    user: User,
    course: Course,
    cls: CourseClass,
    mode: Mode,
    message: str | None,
    *,
    new: bool = False,
) -> TutorSession:
    """Add the learner's message (if any) and the Tutor's reply. Nothing is saved if
    the Tutor doesn't answer, so a failed turn can simply be sent again."""
    variables = class_variables(db, course, cls)
    session = None if new else latest_session(db, user, cls, mode)
    transcript = list(session.transcript) if session else []
    now = datetime.now(UTC).isoformat()
    if message and message.strip():
        transcript.append({"role": "user", "content": message.strip(), "at": now})
    elif session is not None and transcript:
        return session  # nothing new to send
    session_id = session.id if session else None
    db.commit()

    reply = llm.structured(
        PROMPTS[mode],
        TutorReply,
        variables={**variables, "transcript": transcript[-HISTORY:]},
        actor=ACTOR,
        course_id=course.id,
        max_tokens=2000,
    )
    transcript.append({"role": "assistant", "content": reply.reply, "at": now})
    notes = [{**n.model_dump(), "at": now} for n in reply.notes]
    if session_id is None:
        session = TutorSession(
            user_id=user.id, course_id=course.id, class_id=cls.id, mode=mode,
            transcript=transcript, notes=notes,
        )  # fmt: skip
        db.add(session)
    else:
        session = db.get_one(TutorSession, session_id)
        session.transcript = transcript
        session.notes = [*session.notes, *notes]
    db.commit()
    return session


def session_view(session: TutorSession | None, mode: str) -> dict[str, Any]:
    if session is None:
        return {"id": None, "mode": mode, "transcript": [], "notes": []}
    return {
        "id": str(session.id),
        "mode": session.mode,
        "transcript": [{"role": m["role"], "content": m["content"]} for m in session.transcript],
        "notes": session.notes,
    }


def course_notes(db: Session, user: User, course: Course, limit: int = 100) -> list[dict[str, Any]]:
    """Everything the Tutor noted, newest first, with the class it came from."""
    rows = db.execute(
        select(TutorSession, CourseClass.title)
        .join(CourseClass, CourseClass.id == TutorSession.class_id)
        .where(TutorSession.user_id == user.id, TutorSession.course_id == course.id)
        .order_by(TutorSession.updated_at.desc())
    ).all()
    out = [{**n, "class_title": title, "mode": s.mode} for s, title in rows for n in s.notes]
    out.sort(key=lambda n: n.get("at", ""), reverse=True)
    return out[:limit]
