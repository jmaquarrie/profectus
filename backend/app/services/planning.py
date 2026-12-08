"""Milestone planning: Architect drafts → staging → code checks → learner accepts → promotion."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.milestone_plan import MilestonePlan, check_plan, next_level, overall_level
from app.domain.schedule import (
    forecast_gate_date,
    schedule_classes,
    sessions_per_class,
    week_start,
)
from app.domain.versioning import apply_change, create_versioned, record_change
from app.llm.client import LLMClient
from app.models import (
    Course,
    CourseClass,
    Diagnostic,
    GateExam,
    Milestone,
    Objective,
    StagingDraft,
    Topic,
    TopicMap,
    WeeklyTarget,
)
from app.models.enums import (
    CourseStatus,
    DraftKind,
    DraftStatus,
    DreyfusLevel,
    MilestoneStatus,
)

ACTOR = "architect"
VALIDATOR = "plan_validator"


def plan_levels(diag: Diagnostic | None, topic_map: TopicMap) -> tuple[DreyfusLevel, DreyfusLevel]:
    weights = {t["key"]: float(t["weight"]) for t in topic_map.topics}
    start = overall_level(diag.results if diag else {}, weights)
    return start, next_level(start)


def capacity(course: Course) -> tuple[int, int]:
    avail = course.settings.get("availability", {})
    return int(avail.get("days_per_week") or 3), int(avail.get("minutes_per_session") or 30)


def preview(course: Course, plan: MilestonePlan, settings: Settings, start: date) -> dict[str, Any]:
    """Figures shown with a staged plan. All computed here, none by the LLM."""
    days, minutes = capacity(course)
    n_classes = sum(len(t.classes) for t in plan.topics)
    dates = schedule_classes(
        n_classes, start, days, sessions_per_class(settings.class_minutes, minutes)
    )
    gate = forecast_gate_date(dates)
    return {
        "topics": len(plan.topics),
        "objectives": sum(len(t.objectives) for t in plan.topics),
        "classes": n_classes,
        "first_class": dates[0].isoformat() if dates else None,
        "forecast_gate_date": gate.isoformat() if gate else None,
        "sessions_per_week": days,
        "minutes_per_session": minutes,
    }


def stage_plan(
    db: Session,
    settings: Settings,
    course: Course,
    topic_map: TopicMap,
    plan: MilestonePlan,
    *,
    submitted_by: str,
    reason: str,
    levels: tuple[DreyfusLevel, DreyfusLevel],
    today: date | None = None,
) -> StagingDraft:
    """Stage a plan and run the code checks; approved drafts await the learner."""
    check = check_plan(
        plan,
        topic_map.topics,
        min_topics=settings.plan_min_topics,
        max_topics=settings.plan_max_topics,
    )
    if check.ok:
        # A newer approved plan supersedes any older one still awaiting review.
        db.execute(
            update(StagingDraft)
            .where(
                StagingDraft.course_id == course.id,
                StagingDraft.kind == DraftKind.milestone_plan,
                StagingDraft.status == DraftStatus.approved,
            )
            .values(  # bulk UPDATE skips the ORM guard, so version it explicitly
                status=DraftStatus.rejected,
                reason="Superseded by a newer plan",
                version=StagingDraft.version + 1,
                created_by=VALIDATOR,
            )
            .execution_options(synchronize_session=False)
        )
    draft = create_versioned(
        db,
        StagingDraft(
            course_id=course.id,
            kind=DraftKind.milestone_plan,
            target_ref=f"courses:{course.id}",
            payload={
                "plan": plan.model_dump(mode="json"),
                "level_from": levels[0].value,
                "level_to": levels[1].value,
                "topic_map_id": str(topic_map.id),
            },
            status=DraftStatus.approved if check.ok else DraftStatus.rejected,
            audit_report={
                "errors": check.errors,
                "warnings": check.warnings,
                "preview": preview(course, plan, settings, today or date.today()),
            },
            audited_by=VALIDATOR,
            audited_at=datetime.now(UTC),
        ),
        actor=submitted_by,
        reason=reason,
        summary=f"Staged a milestone plan ({'passed' if check.ok else 'failed'} checks)",
    )
    return draft


def draft_plan(
    db: Session,
    llm: LLMClient,
    settings: Settings,
    course: Course,
    topic_map: TopicMap,
    diag: Diagnostic | None,
    feedback: str | None = None,
) -> StagingDraft:
    """Ask the Architect for a plan; one repair round if the code checks fail."""
    levels = plan_levels(diag, topic_map)
    days, minutes = capacity(course)
    results = diag.results if diag else {}
    base_vars = {
        "goal": course.goal,
        "definition_of_done": course.definition_of_done,
        "skill_type": course.skill_type.value if course.skill_type else "unknown",
        "days_per_week": days,
        "minutes_per_session": minutes,
        "formats": course.settings.get("formats", []),
        "topics": [
            {**t, "diagnosed": results.get(t["key"], {}).get("level")} for t in topic_map.topics
        ],
        "level_from": levels[0].value,
        "level_to": levels[1].value,
        "target_topics": settings.plan_target_topics,
        "min_topics": settings.plan_min_topics,
        "max_topics": settings.plan_max_topics,
        "classes_per_topic": settings.plan_classes_per_topic,
        "class_minutes": settings.class_minutes,
        "feedback": (feedback or "").strip() or None,
    }
    reason = (
        f"Revised at the learner's request: {base_vars['feedback']}"
        if base_vars["feedback"]
        else "First milestone plan from the kickoff, topic map and diagnostic"
    )
    course_id = course.id
    db.commit()

    problems: list[str] = []
    draft: StagingDraft | None = None
    for _attempt in range(2):
        plan = llm.structured(
            "milestone/outline",
            MilestonePlan,
            variables={**base_vars, "problems": problems},
            actor=ACTOR,
            course_id=course_id,
            max_tokens=32000,
        )
        course = db.get_one(Course, course_id)
        draft = stage_plan(
            db, settings, course, topic_map, plan, submitted_by=ACTOR, reason=reason, levels=levels
        )
        db.commit()
        if draft.status == DraftStatus.approved:
            return draft
        problems = list((draft.audit_report or {}).get("errors", []))
    assert draft is not None
    return draft


def accept_plan(
    db: Session, settings: Settings, course: Course, draft: StagingDraft, today: date | None = None
) -> Milestone:
    """Promote an approved plan to live milestone content. Done by the app, never by agents."""
    if draft.status != DraftStatus.approved or draft.kind != DraftKind.milestone_plan:
        raise HTTPException(status.HTTP_409_CONFLICT, "That plan can't be accepted")
    plan = MilestonePlan.model_validate(draft.payload["plan"])
    today = today or date.today()
    reason = "Milestone plan accepted by the learner"
    days, minutes = capacity(course)
    order = (
        db.scalar(
            select(Milestone.order)
            .where(Milestone.course_id == course.id)
            .order_by(Milestone.order.desc())
            .limit(1)
        )
        or 0
    ) + 1

    n_classes = sum(len(t.classes) for t in plan.topics)
    dates = iter(
        schedule_classes(
            n_classes, today, days, sessions_per_class(settings.class_minutes, minutes)
        )
    )
    all_dates: list[date] = []

    milestone = create_versioned(
        db,
        Milestone(
            course_id=course.id,
            order=order,
            title=plan.title,
            level_from=DreyfusLevel(draft.payload["level_from"]),
            level_to=DreyfusLevel(draft.payload["level_to"]),
            status=MilestoneStatus.active,
        ),
        actor=ACTOR,
        reason=reason,
        log=False,
    )
    for t_i, pt in enumerate(plan.topics, start=1):
        topic = create_versioned(
            db,
            Topic(
                milestone_id=milestone.id,
                title=pt.title,
                order=t_i,
                source_refs=[{"topic_map_key": k} for k in pt.source_topic_keys],
            ),
            actor=ACTOR,
            reason=reason,
            log=False,
        )
        for o_i, po in enumerate(pt.objectives, start=1):
            create_versioned(
                db,
                Objective(
                    topic_id=topic.id, order=o_i, statement=po.statement, bloom_level=po.bloom_level
                ),
                actor=ACTOR,
                reason=reason,
                log=False,
            )
        for c_i, pc in enumerate(pt.classes, start=1):
            when = next(dates)
            all_dates.append(when)
            create_versioned(
                db,
                CourseClass(topic_id=topic.id, order=c_i, title=pc.title, scheduled_for=when),
                actor=ACTOR,
                reason=reason,
                log=False,
            )
    gate = forecast_gate_date(all_dates)
    apply_change(
        db, milestone, {"forecast_date": gate}, actor="system", reason="Forecast from schedule"
    )
    create_versioned(
        db,
        GateExam(milestone_id=milestone.id, capstone_brief=plan.capstone_brief),
        actor=ACTOR,
        reason="Capstone brief from the milestone plan; exam items are set by the Examiner",
        log=False,
    )
    avail = course.settings.get("availability", {})
    create_versioned(
        db,
        WeeklyTarget(
            course_id=course.id,
            week_start=week_start(today),
            plan={
                "sessions": days,
                "minutes_per_session": minutes,
                "commute_audio": 5 if avail.get("commute_audio") else 0,
                "recommended_materials": 1,
            },
        ),
        actor="system",
        reason="First weekly target from kickoff capacity",
        log=False,
    )
    apply_change(
        db,
        course,
        {"status": CourseStatus.active, "current_milestone_id": milestone.id},
        actor="user",
        reason=reason,
        summary="Started the course",
    )
    draft.status = DraftStatus.promoted
    draft.promoted_at = datetime.now(UTC)
    draft.version += 1
    draft.created_by = "system"
    draft.reason = "Promoted to live content"
    record_change(
        db,
        summary=(
            f"Milestone {order} planned: {len(plan.topics)} topics, {n_classes} classes, "
            f"{milestone.level_from.value} to {milestone.level_to.value}"
            + (f", gate forecast {gate:%-d %b %Y}" if gate else "")
        ),
        reason=reason,
        actor=ACTOR,
        ref=f"milestones:{milestone.id}",
        course_id=course.id,
        version=1,
    )
    db.commit()
    return milestone


def find_draft(db: Session, course_id: uuid.UUID, draft_id: uuid.UUID) -> StagingDraft:
    draft = db.get(StagingDraft, draft_id)
    if draft is None or draft.course_id != course_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan not found")
    return draft
