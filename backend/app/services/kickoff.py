"""Course kickoff: start a course, hold the conversation, finish it."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.db.base import USER
from app.domain.kickoff import (
    OPENING_MESSAGE,
    KickoffCapture,
    KickoffTurn,
    course_title,
    merge_capture,
    missing_fields,
)
from app.domain.versioning import apply_change, create_versioned
from app.llm.client import LLMClient
from app.models import Course, KickoffSession, User
from app.models.enums import KickoffStatus

ACTOR = "kickoff_guide"


def start_course(db: Session, user: User) -> tuple[Course, KickoffSession]:
    course = create_versioned(
        db,
        Course(user_id=user.id, title="New course"),
        actor=USER,
        reason="Started a new course",
    )
    kickoff = KickoffSession(
        course_id=course.id,
        transcript=[{"role": "assistant", "content": OPENING_MESSAGE}],
        captured=KickoffCapture().model_dump(mode="json"),
    )
    db.add(kickoff)
    db.commit()
    return course, kickoff


def send_message(
    db: Session, llm: LLMClient, course: Course, kickoff: KickoffSession, content: str
) -> KickoffSession:
    """One conversation turn. On an LLM failure nothing is saved (the caller maps it)."""
    content = content.strip()
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Message is empty")
    if kickoff.status != KickoffStatus.in_progress:
        raise HTTPException(status.HTTP_409_CONFLICT, "This kickoff is already finished")

    capture = KickoffCapture.model_validate(kickoff.captured)
    transcript: list[dict[str, Any]] = [*kickoff.transcript, {"role": "user", "content": content}]
    course_id = course.id
    db.commit()  # don't hold a transaction open while waiting for the LLM

    turn = llm.structured(
        "kickoff/converse",
        KickoffTurn,
        variables={
            "capture": capture.model_dump_json(),
            "missing": missing_fields(capture),
            "transcript": transcript,
        },
        actor=ACTOR,
        course_id=course_id,
    )

    merged = merge_capture(capture, turn.updates)
    kickoff.transcript = [*transcript, {"role": "assistant", "content": turn.reply.strip()}]
    kickoff.captured = merged.model_dump(mode="json")
    db.commit()
    return kickoff


def complete_kickoff(db: Session, course: Course, kickoff: KickoffSession) -> Course:
    capture = KickoffCapture.model_validate(kickoff.captured)
    missing = missing_fields(capture)
    if missing:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Still need: {', '.join(missing)}")
    if kickoff.status == KickoffStatus.completed:
        return course
    apply_change(
        db,
        course,
        {
            "title": course_title(capture),
            "goal": capture.goal,
            "definition_of_done": capture.definition_of_done,
            "skill_type": capture.skill_type,
            "settings": {
                "why": capture.why,
                "availability": capture.availability.model_dump(mode="json"),
                "motivation": capture.motivation.model_dump(mode="json"),
                "formats": list(capture.formats),
                "data_permissions": list(capture.data_permissions),
            },
        },
        actor=USER,
        reason="Captured at course kickoff",
        summary="Set the course goal, capacity and preferences from the kickoff conversation",
    )
    kickoff.status = KickoffStatus.completed
    db.commit()
    return course
