"""Diagnostic test: generation (via Hermes) and scoring (code)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.diagnostic import DiagnosticDraft, coverage, prepare_items, score, select_topics
from app.llm.client import LLMClient
from app.llm.types import StructuredOutputError
from app.models import Course, Diagnostic, TopicMap
from app.models.enums import DiagnosticStatus
from app.services.courses import latest_diagnostic

ACTOR = "examiner"  # assessment comes from the Examiner role, never the Author


def get_or_create(
    db: Session, llm: LLMClient, settings: Settings, course: Course, topic_map: TopicMap
) -> Diagnostic:
    existing = latest_diagnostic(db, course.id)
    if existing is not None and existing.status == DiagnosticStatus.in_progress:
        return existing

    chosen = select_topics(topic_map.topics, settings.diagnostic_topics)
    order = [t["key"] for t in chosen]
    variables = {"goal": course.goal, "topics": chosen}
    course_id, topic_map_id = course.id, topic_map.id
    db.commit()

    draft = llm.structured(
        "diagnostic/generate",
        DiagnosticDraft,
        variables=variables,
        actor=ACTOR,
        course_id=course_id,
        max_tokens=12000,
    )
    items = prepare_items(draft, order)
    if coverage(items, set(order)) < settings.diagnostic_min_coverage:
        raise StructuredOutputError("diagnostic did not cover enough topics with valid questions")

    diag = Diagnostic(course_id=course_id, topic_map_id=topic_map_id, items=items, created_by=ACTOR)
    db.add(diag)
    db.commit()
    return diag


def submit_answers(db: Session, diag: Diagnostic, answers: dict[str, int | None]) -> Diagnostic:
    if diag.status == DiagnosticStatus.completed:
        raise HTTPException(status.HTTP_409_CONFLICT, "This diagnostic is already finished")
    ids = {it["id"] for it in diag.items}
    unknown = set(answers) - ids
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown question ids")
    missing = ids - set(answers)
    if missing:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Answer every question (choose 'I don't know' if unsure): {len(missing)} left",
        )
    diag.answers = {k: v for k, v in answers.items()}
    diag.results = score(diag.items, answers)
    diag.status = DiagnosticStatus.completed
    diag.updated_at = datetime.now(UTC)
    db.commit()
    return diag
