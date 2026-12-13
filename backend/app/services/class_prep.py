"""Class preparation: Author writes, Examiner sets the check, code validates, app promotes.

Flow for one class (all through Hermes, synchronously):

1. Author drafts the material from the objectives and curriculum sources (one repair round).
2. Examiner writes the check questions from the objectives only (one repair round).
3. Both drafts are staged together with the code checks' report.
4. If they pass, the app promotes them: items, a new class version and a changelog entry.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.class_content import (
    RENDERABLE_ACTIVITIES,
    ClassCheck,
    ClassMaterial,
    FlashCard,
    McqItem,
    NumericItem,
    answer_spec,
    check_check,
    check_material,
    flashcard_spec,
    render_worked_example,
)
from app.domain.versioning import apply_change, create_versioned, new_class_version
from app.llm.client import LLMClient
from app.llm.types import LLMError
from app.models import (
    AssetType,
    Course,
    CourseClass,
    CurriculumSource,
    Item,
    Milestone,
    Mistake,
    Objective,
    StagingDraft,
    Topic,
)
from app.models.enums import ClassStatus, CourseStatus, DraftKind, DraftStatus

log = structlog.get_logger(__name__)

AUTHOR = "author"
EXAMINER = "examiner"
VALIDATOR = "content_validator"
FINISHED = (ClassStatus.completed, ClassStatus.skipped)


class ContentRejected(RuntimeError):
    """The drafts failed the code checks twice; nothing was promoted."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors[:5]))
        self.errors = errors


@dataclass
class ClassContext:
    course: Course
    milestone: Milestone
    topic: Topic
    course_class: CourseClass
    objectives: list[Objective]
    variables: dict[str, Any]


def allowed_activities(db: Session) -> dict[str, str]:
    enabled = set(db.scalars(select(AssetType.key).where(AssetType.enabled.is_(True))))
    return {k: v for k, v in RENDERABLE_ACTIVITIES.items() if k in enabled}


def recent_misconceptions(db: Session, course_id: uuid.UUID, limit: int = 5) -> list[str]:
    rows = db.execute(
        select(Mistake.misconception_tag, Mistake.created_at)
        .join(Objective, Objective.id == Mistake.objective_id)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Milestone, Milestone.id == Topic.milestone_id)
        .where(
            Milestone.course_id == course_id,
            Mistake.resolved_at.is_(None),
            Mistake.misconception_tag.is_not(None),
        )
        .order_by(Mistake.created_at.desc())
        .limit(limit * 3)
    ).all()
    out: list[str] = []
    for tag, _ in rows:
        if tag and tag not in out:
            out.append(tag)
    return out[:limit]


def class_context(db: Session, settings: Settings, course_class: CourseClass) -> ClassContext:
    topic = db.get_one(Topic, course_class.topic_id)
    milestone = db.get_one(Milestone, topic.milestone_id)
    course = db.get_one(Course, milestone.course_id)
    objectives = list(
        db.scalars(
            select(Objective).where(Objective.topic_id == topic.id).order_by(Objective.order)
        )
    )
    siblings = list(
        db.scalars(
            select(CourseClass).where(CourseClass.topic_id == topic.id).order_by(CourseClass.order)
        )
    )
    previous = db.scalars(
        select(CourseClass.title)
        .join(Topic, Topic.id == CourseClass.topic_id)
        .where(
            Topic.milestone_id == milestone.id,
            CourseClass.scheduled_for < (course_class.scheduled_for or date.max),
        )
        .order_by(CourseClass.scheduled_for.desc())
        .limit(3)
    ).all()
    sources = db.scalars(
        select(CurriculumSource)
        .where(CurriculumSource.course_id == course.id)
        .order_by(CurriculumSource.weight.desc())
    ).all()
    variables = {
        "class_minutes": settings.class_minutes,
        "level_from": milestone.level_from.value,
        "level_to": milestone.level_to.value,
        "goal": course.goal,
        "skill_type": course.skill_type.value if course.skill_type else "unknown",
        "formats": course.settings.get("formats", []),
        "topic_title": topic.title,
        "topic_summary": None,
        "objectives": [
            {"statement": o.statement, "bloom_level": o.bloom_level.value} for o in objectives
        ],
        "class_title": course_class.title,
        "class_position": course_class.order,
        "class_count": len(siblings),
        "sibling_titles": [c.title for c in siblings if c.id != course_class.id],
        "previous_titles": list(reversed(previous)),
        "mistakes": recent_misconceptions(db, course.id),
        "sources": [{"title": s.title, "url": s.url, "why": s.why_chosen} for s in sources],
        "activities": allowed_activities(db),
    }
    return ClassContext(course, milestone, topic, course_class, objectives, variables)


def _draft_material(
    llm: LLMClient, ctx: ClassContext, allowed: set[str]
) -> tuple[ClassMaterial, list[str], list[str]]:
    problems: list[str] = []
    for _attempt in range(2):
        material = llm.structured(
            "class/write",
            ClassMaterial,
            variables={**ctx.variables, "problems": problems},
            actor=AUTHOR,
            course_id=ctx.course.id,
            max_tokens=16000,
        )
        check = check_material(material, len(ctx.objectives), allowed)
        if check.ok:
            return material, [], check.warnings
        problems = check.errors
    return material, problems, check.warnings


def _draft_check(llm: LLMClient, ctx: ClassContext) -> tuple[ClassCheck, list[str], list[str]]:
    # The Examiner gets the objectives and class title only, never the material.
    keys = (
        "goal", "level_from", "level_to", "topic_title", "objectives",
        "class_title", "class_position", "class_count",
    )  # fmt: skip
    base = {k: ctx.variables[k] for k in keys}
    problems: list[str] = []
    for _attempt in range(2):
        drafted = llm.structured(
            "class/check",
            ClassCheck,
            variables={**base, "problems": problems},
            actor=EXAMINER,
            course_id=ctx.course.id,
            max_tokens=8000,
        )
        check = check_check(drafted, len(ctx.objectives))
        if check.ok:
            return drafted, [], check.warnings
        problems = check.errors
    return drafted, problems, check.warnings


def _make_item(
    db: Session,
    draft: McqItem | NumericItem | FlashCard,
    objectives: list[Objective],
    *,
    actor: str,
    reason: str,
) -> Item:
    if isinstance(draft, FlashCard):
        kind, (prompt, spec, by_code) = "flashcard", flashcard_spec(draft)
    else:
        kind, (prompt, spec, by_code) = draft.kind, answer_spec(draft)
    return create_versioned(
        db,
        Item(
            objective_id=objectives[draft.objective - 1].id,
            kind=kind,
            prompt=prompt,
            answer_spec=spec,
            generated_by_code=by_code,
        ),
        actor=actor,
        reason=reason,
        log=False,
    )


def promote(
    db: Session, ctx: ClassContext, draft: StagingDraft, material: ClassMaterial, check: ClassCheck
) -> None:
    """Turn an approved draft into live content. Done by the app, never by agents."""
    cls, objectives = ctx.course_class, ctx.objectives
    reason = (
        f"Prepared ahead of the class on {cls.scheduled_for:%-d %b}"
        if cls.scheduled_for
        else "Prepared"
    )
    act = material.activity
    practice = [
        _make_item(db, it, objectives, actor=AUTHOR, reason=reason)
        for it in (act.cards if act.asset_type_key == "flashcards" else act.items)
    ]
    checks = [_make_item(db, it, objectives, actor=EXAMINER, reason=reason) for it in check.items]
    report = draft.audit_report or {}
    content = {
        "summary": material.summary,
        "sources": [s.model_dump() for s in material.sources],
        "sections": [s.model_dump() for s in material.sections],
        "worked_example": (
            render_worked_example(material.worked_example) if material.worked_example else None
        ),
        "activity": {
            "asset_type_key": act.asset_type_key,
            "title": act.title,
            "instructions": act.instructions,
            "item_ids": [str(i.id) for i in practice],
        },
        "check": {"item_ids": [str(i.id) for i in checks]},
        "homework": material.homework.model_dump() if material.homework else None,
        "warnings": report.get("warnings", []),
        "draft_id": str(draft.id),
    }
    new_class_version(
        db,
        cls,
        content,
        actor=AUTHOR,
        reason=reason,
        summary=f"Prepared class '{cls.title}' ({len(checks)} check questions)",
    )
    apply_change(db, cls, {"status": ClassStatus.live}, actor="system", reason=reason, log=False)
    draft.status = DraftStatus.promoted
    draft.promoted_at = datetime.now(UTC)
    draft.version += 1
    draft.created_by = "system"
    draft.reason = "Promoted to live content"


def prepare_class(
    db: Session, llm: LLMClient, settings: Settings, class_id: uuid.UUID
) -> CourseClass:
    """Prepare one class now. Idempotent: a class that already has content is left alone."""
    cls = db.get_one(CourseClass, class_id)
    if cls.current_version_id is not None or cls.status in FINISHED:
        return cls
    ctx = class_context(db, settings, cls)
    allowed = set(ctx.variables["activities"])
    course_id = ctx.course.id
    db.commit()  # hold no transaction open during the (slow) LLM calls

    material, m_errors, m_warnings = _draft_material(llm, ctx, allowed)
    check, c_errors, c_warnings = _draft_check(llm, ctx)
    errors = [f"Author: {e}" for e in m_errors] + [f"Examiner: {e}" for e in c_errors]

    cls = db.get_one(CourseClass, class_id)
    if cls.current_version_id is not None:  # prepared meanwhile (e.g. by the nightly run)
        return cls
    ctx = class_context(db, settings, cls)
    draft = create_versioned(
        db,
        StagingDraft(
            course_id=course_id,
            kind=DraftKind.class_version,
            target_ref=f"classes:{cls.id}",
            payload={
                "material": material.model_dump(mode="json"),
                "check": check.model_dump(mode="json"),
            },
            status=DraftStatus.rejected if errors else DraftStatus.approved,
            audit_report={"errors": errors, "warnings": m_warnings + c_warnings},
            audited_by=VALIDATOR,
            audited_at=datetime.now(UTC),
        ),
        actor=AUTHOR,
        reason=f"Content for class '{cls.title}'",
        log=False,
    )
    if errors:
        db.commit()
        log.warning("class_rejected", class_id=str(cls.id), errors=errors)
        raise ContentRejected(errors)
    promote(db, ctx, draft, material, check)
    db.commit()
    return cls


def upcoming_classes(db: Session, course_id: uuid.UUID, window: int) -> list[CourseClass]:
    """The next `window` unfinished classes of the course's current milestone."""
    course = db.get_one(Course, course_id)
    if course.current_milestone_id is None:
        return []
    return list(
        db.scalars(
            select(CourseClass)
            .join(Topic, Topic.id == CourseClass.topic_id)
            .where(
                Topic.milestone_id == course.current_milestone_id,
                CourseClass.status.not_in(FINISHED),
            )
            .order_by(CourseClass.scheduled_for, Topic.order, CourseClass.order)
            .limit(window)
        )
    )


def prepare_upcoming(
    db: Session, llm: LLMClient, settings: Settings, *, window: int | None = None
) -> dict[str, list[str]]:
    """Keep the rolling window of classes ready for every active course (nightly)."""
    window = window or settings.generation_window_size
    from app.services.rescheduling import reschedule_all

    reschedule_all(db, settings)  # date the window correctly before preparing it
    done: list[str] = []
    failed: list[str] = []
    course_ids = db.scalars(select(Course.id).where(Course.status == CourseStatus.active)).all()
    for course_id in course_ids:
        for cls in upcoming_classes(db, course_id, window):
            if cls.current_version_id is not None:
                continue
            title = cls.title
            try:
                prepare_class(db, llm, settings, cls.id)
                done.append(title)
            except LLMError as e:  # Hermes is down or misbehaving: stop, try again next run
                db.rollback()
                log.error("class_prepare_stopped", class_id=str(cls.id), error=str(e))
                failed.append(f"{title}: {e}")
                return {"prepared": done, "failed": failed}
            except ContentRejected as e:  # keep going: one bad class must not block the rest
                failed.append(f"{title}: {e}")
    return {"prepared": done, "failed": failed}
