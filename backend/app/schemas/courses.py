from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field


class CourseSummary(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    stage: str


class KickoffState(BaseModel):
    status: str
    transcript: list[dict[str, Any]]
    capture: dict[str, Any]
    missing: list[str]
    step: str


class CourseDetail(CourseSummary):
    goal: str | None
    definition_of_done: str | None
    skill_type: str | None
    settings: dict[str, Any]
    kickoff: KickoffState | None
    topic_map: dict[str, Any] | None = None
    diagnostic: dict[str, Any] | None = None
    plan: dict[str, Any] | None = None
    milestone: dict[str, Any] | None = None
    today: dict[str, Any] | None = None


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class DiagnosticAnswers(BaseModel):
    """Chosen option index per question id; null means "I don't know"."""

    answers: dict[str, int | None]


class PlanRequest(BaseModel):
    feedback: str | None = Field(default=None, max_length=4000)


class AcceptPlan(BaseModel):
    draft_id: uuid.UUID
