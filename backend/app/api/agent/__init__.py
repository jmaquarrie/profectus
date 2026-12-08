"""Agent API for Hermes agents: token auth, one scope per endpoint, mounted at /agent.

Agents never touch the database: they read context and submit drafts here.
Promotion of approved drafts to live content is done by the app, not agents.
Handlers are Phase 0 stubs (501) — auth and scopes are real.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.auth.deps import AgentPrincipal, DbSession, current_agent, require_scope
from app.auth.scopes import Scope
from app.domain.milestone_plan import MilestonePlan
from app.models import Course
from app.services import planning
from app.services.courses import latest_diagnostic, latest_topic_map

router = APIRouter(prefix="/agent", tags=["agent"])


def not_implemented(endpoint: str, phase: int) -> NoReturn:
    raise HTTPException(
        status.HTTP_501_NOT_IMPLEMENTED,
        detail={"message": "Not implemented yet", "endpoint": endpoint, "phase": phase},
    )


def scoped(scope: Scope) -> list[Any]:
    return [Depends(require_scope(scope))]


@router.get("/whoami")
def whoami(agent: Annotated[AgentPrincipal, Depends(current_agent)]) -> dict[str, Any]:
    """Any valid token: echo the agent and its scopes (used by the install check)."""
    return {"agent": agent.agent, "scopes": sorted(agent.scopes)}


@router.get("/context/next-classes", dependencies=scoped(Scope.context_read))
def next_classes_context(course_id: Annotated[uuid.UUID, Query()]) -> None:
    """Scout, Author: next 3-5 classes, objectives, recent mistakes, profile summary."""
    not_implemented("GET /agent/context/next-classes", 5)


@router.post("/research-log", dependencies=scoped(Scope.research_write))
def submit_research_log() -> None:
    """Scout: record queries and sources."""
    not_implemented("POST /agent/research-log", 5)


@router.post("/drafts", dependencies=scoped(Scope.drafts_write))
def submit_draft() -> None:
    """Author: submit a draft asset or class version to staging."""
    not_implemented("POST /agent/drafts", 5)


@router.get("/drafts", dependencies=scoped(Scope.drafts_read))
def list_drafts(draft_status: Annotated[str, Query(alias="status")] = "pending") -> None:
    """Auditor: drafts awaiting audit."""
    not_implemented("GET /agent/drafts", 5)


@router.post("/drafts/{draft_id}/audit", dependencies=scoped(Scope.drafts_audit))
def audit_draft(draft_id: uuid.UUID) -> None:
    """Auditor: approve/reject with report."""
    not_implemented("POST /agent/drafts/{id}/audit", 5)


@router.post("/profile-updates", dependencies=scoped(Scope.profile_propose))
def propose_profile_update() -> None:
    """Analyst: propose learner-profile changes."""
    not_implemented("POST /agent/profile-updates", 4)


@router.get("/progress-summary", dependencies=scoped(Scope.progress_read))
def progress_summary(course_id: Annotated[uuid.UUID, Query()]) -> None:
    """Analyst, Coach, Architect: mastery, engagement, check-ins, journal."""
    not_implemented("GET /agent/progress-summary", 2)


class MilestonePlanSubmission(BaseModel):
    course_id: uuid.UUID
    plan: MilestonePlan
    reason: str = Field(min_length=1)


@router.post("/milestone-plan", status_code=status.HTTP_201_CREATED)
def submit_milestone_plan(
    body: MilestonePlanSubmission,
    request: Request,
    db: DbSession,
    agent: Annotated[AgentPrincipal, Depends(require_scope(Scope.milestone_propose))],
) -> dict[str, Any]:
    """Architect: submit/revise a milestone outline. It lands in staging and is
    checked by code; promotion to live content is done by the app, not the agent."""
    course = db.get(Course, body.course_id)
    topic_map = latest_topic_map(db, body.course_id) if course else None
    if course is None or topic_map is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course or topic map not found")
    levels = planning.plan_levels(latest_diagnostic(db, course.id), topic_map)
    draft = planning.stage_plan(
        db,
        request.app.state.settings,
        course,
        topic_map,
        body.plan,
        submitted_by=agent.agent,
        reason=body.reason,
        levels=levels,
    )
    db.commit()
    report = draft.audit_report or {}
    return {
        "draft_id": str(draft.id),
        "status": draft.status.value,
        "errors": report.get("errors", []),
        "warnings": report.get("warnings", []),
    }


@router.post("/emails/morning", dependencies=scoped(Scope.email_submit))
def submit_morning_email() -> None:
    """Coach: submit the morning email content for sending."""
    not_implemented("POST /agent/emails/morning", 2)


@router.post("/exams", dependencies=scoped(Scope.exams_write))
def create_exam() -> None:
    """Examiner: set a gate exam (from objectives only)."""
    not_implemented("POST /agent/exams", 3)


@router.post("/exams/{exam_id}/marks", dependencies=scoped(Scope.exams_write))
def submit_exam_marks(exam_id: uuid.UUID) -> None:
    """Examiner: mark a gate exam against its rubric."""
    not_implemented("POST /agent/exams/{id}/marks", 3)
