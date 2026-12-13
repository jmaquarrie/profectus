"""The daily practice loop: answers, mistakes, reviews, mastery, class completion."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.class_content import mark, public_item, reveal
from app.domain.mastery import mean_mastery, objective_mastery
from app.domain.review import CardState, interleave, review
from app.domain.schedule import week_start
from app.domain.versioning import apply_change, create_versioned
from app.models import (
    Attempt,
    ClassVersion,
    Course,
    CourseClass,
    EngagementEvent,
    Homework,
    Item,
    JournalEntry,
    Milestone,
    Mistake,
    Objective,
    ReviewCard,
    Topic,
    User,
)
from app.models.enums import ClassStatus, EngagementType, HomeworkStatus

SOURCES = ("warm_up", "activity", "check", "review")
EXAMINER = "examiner"
WARM_UP_SIZE = 3


# --- time ---------------------------------------------------------------------------


def user_now(user: User) -> datetime:
    return datetime.now(ZoneInfo(user.timezone or "Europe/London"))


def user_today(user: User) -> date:
    return user_now(user).date()


# --- ownership ------------------------------------------------------------------------


def course_of_objective(db: Session, objective_id: uuid.UUID) -> uuid.UUID | None:
    return db.scalar(
        select(Milestone.course_id)
        .join(Topic, Topic.milestone_id == Milestone.id)
        .join(Objective, Objective.topic_id == Topic.id)
        .where(Objective.id == objective_id)
    )


def get_class(db: Session, course: Course, class_id: uuid.UUID) -> CourseClass:
    cls = db.get(CourseClass, class_id)
    if cls is not None:
        course_id = db.scalar(
            select(Milestone.course_id)
            .join(Topic, Topic.milestone_id == Milestone.id)
            .where(Topic.id == cls.topic_id)
        )
        if course_id == course.id:
            return cls
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Class not found")


def get_item(db: Session, course: Course, item_id: uuid.UUID) -> Item:
    item = db.get(Item, item_id)
    if item is None or course_of_objective(db, item.objective_id) != course.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    return item


# --- answering ------------------------------------------------------------------------


def _previous(
    db: Session, user: User, item: Item, source: str, class_id: uuid.UUID | None
) -> Attempt | None:
    """An earlier answer to the same question in the same place (answers are final)."""
    q = select(Attempt).where(
        Attempt.item_id == item.id, Attempt.user_id == user.id, Attempt.source == source
    )
    if source == "review":
        start = datetime.combine(user_today(user), datetime.min.time(), ZoneInfo(user.timezone))
        q = q.where(Attempt.created_at >= start)
    else:
        q = q.where(Attempt.response["class_id"].astext == str(class_id))
    return db.scalars(q.order_by(Attempt.created_at.desc()).limit(1)).first()


def result_of(item: Item, attempt: Attempt) -> dict[str, Any]:
    value = attempt.response.get("value")
    marking = mark(item.kind, item.answer_spec, value)
    return {
        "item_id": str(item.id),
        "response": value,
        "correct": bool(attempt.correct),
        "dont_know": marking.dont_know,
        "misconception": marking.misconception,
        **reveal(item.kind, item.answer_spec),
    }


def _schedule_review(db: Session, user: User, item: Item, correct: bool, dont_know: bool) -> None:
    card = db.scalar(
        select(ReviewCard).where(ReviewCard.user_id == user.id, ReviewCard.item_id == item.id)
    )
    if card is None:
        card = ReviewCard(user_id=user.id, item_id=item.id, state="new", reps=0, lapses=0)
        db.add(card)
    new = review(
        CardState(
            state=card.state,
            stability=card.stability,
            difficulty=card.difficulty,
            due=card.due,
            last_review=card.last_review,
            reps=card.reps or 0,
            lapses=card.lapses or 0,
        ),
        correct,
        datetime.now(UTC),
        dont_know=dont_know,
    )
    card.state, card.stability, card.difficulty = new.state, new.stability, new.difficulty
    card.due, card.last_review, card.reps, card.lapses = (
        new.due,
        new.last_review,
        new.reps,
        new.lapses,
    )


def update_mastery(db: Session, objective_id: uuid.UUID, user: User) -> None:
    """Recompute an objective's mastery (Examiner items only) and its milestone's."""
    results = db.scalars(
        select(Attempt.correct)
        .join(Item, Item.id == Attempt.item_id)
        .where(
            Item.objective_id == objective_id,
            Item.created_by == EXAMINER,
            Attempt.user_id == user.id,
        )
        .order_by(Attempt.created_at)
    ).all()
    objective = db.get_one(Objective, objective_id)
    objective.mastery_pct = objective_mastery([bool(r) for r in results])
    db.flush()
    topic = db.get_one(Topic, objective.topic_id)
    milestone = db.get_one(Milestone, topic.milestone_id)
    values = db.scalars(
        select(Objective.mastery_pct)
        .join(Topic, Topic.id == Objective.topic_id)
        .where(Topic.milestone_id == milestone.id)
    ).all()
    milestone.mastery_pct = mean_mastery(values)


def answer(
    db: Session,
    user: User,
    item: Item,
    response: Any,
    source: str,
    class_id: uuid.UUID | None = None,
    duration_s: int | None = None,
) -> dict[str, Any]:
    if source not in SOURCES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown source")
    earlier = _previous(db, user, item, source, class_id)
    if earlier is not None:
        return result_of(item, earlier)
    marking = mark(item.kind, item.answer_spec, response)
    attempt = Attempt(
        item_id=item.id,
        user_id=user.id,
        response={"value": response, "class_id": str(class_id) if class_id else None},
        correct=marking.correct,
        score=1.0 if marking.correct else 0.0,
        duration_s=duration_s,
        source=source,
    )
    db.add(attempt)
    db.flush()
    if marking.correct:
        # Getting it right later closes earlier mistakes on the same question.
        for m in db.scalars(
            select(Mistake)
            .join(Attempt, Attempt.id == Mistake.attempt_id)
            .where(Attempt.item_id == item.id, Mistake.resolved_at.is_(None))
        ):
            m.resolved_at = datetime.now(UTC)
    elif not marking.dont_know:
        db.add(
            Mistake(
                attempt_id=attempt.id,
                objective_id=item.objective_id,
                misconception_tag=(marking.misconception or None),
            )
        )
    _schedule_review(db, user, item, marking.correct, marking.dont_know)
    if item.created_by == EXAMINER:
        update_mastery(db, item.objective_id, user)
    db.commit()
    return result_of(item, attempt)


# --- views of items -------------------------------------------------------------------


def item_views(
    db: Session, user: User, ids: list[uuid.UUID], source: str, class_id: uuid.UUID | None
) -> list[dict[str, Any]]:
    items = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(ids)))}
    out = []
    for item_id in ids:
        item = items.get(item_id)
        if item is None:
            continue
        earlier = _previous(db, user, item, source, class_id)
        out.append(
            {
                "id": str(item.id),
                **public_item(item.kind, item.prompt, item.answer_spec),
                "result": result_of(item, earlier) if earlier else None,
            }
        )
    return out


def _course_items(course_id: uuid.UUID) -> Any:
    return (
        select(Item.id)
        .join(Objective, Objective.id == Item.objective_id)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Milestone, Milestone.id == Topic.milestone_id)
        .where(Milestone.course_id == course_id)
    )


def warm_up(db: Session, user: User, course: Course, cls: CourseClass) -> list[uuid.UUID]:
    """Retrieval warm-up chosen by code: questions already answered here, then due
    reviews from earlier classes, then earlier questions answered wrongly."""
    current = db.get(ClassVersion, cls.current_version_id) if cls.current_version_id else None
    own = set()
    if current:
        own = {uuid.UUID(i) for i in current.content["check"]["item_ids"]}
        own |= {uuid.UUID(i) for i in current.content["activity"]["item_ids"]}
    chosen: list[uuid.UUID] = list(
        db.scalars(
            select(Attempt.item_id)
            .where(
                Attempt.user_id == user.id,
                Attempt.source == "warm_up",
                Attempt.response["class_id"].astext == str(cls.id),
            )
            .order_by(Attempt.created_at)
        )
    )
    in_course = _course_items(course.id)
    due = db.scalars(
        select(ReviewCard.item_id)
        .where(
            ReviewCard.user_id == user.id,
            ReviewCard.item_id.in_(in_course),
            ReviewCard.due <= datetime.now(UTC) + timedelta(days=1),
        )
        .order_by(ReviewCard.due)
        .limit(10)
    ).all()
    wrong = db.scalars(
        select(Attempt.item_id)
        .join(Mistake, Mistake.attempt_id == Attempt.id)
        .where(
            Attempt.user_id == user.id,
            Mistake.resolved_at.is_(None),
            Attempt.item_id.in_(in_course),
        )
        .order_by(Mistake.created_at.desc())
        .limit(10)
    ).all()
    for item_id in [*due, *wrong]:
        if len(chosen) >= WARM_UP_SIZE:
            break
        if item_id and item_id not in own and item_id not in chosen:
            chosen.append(item_id)
    return chosen


# --- class completion -------------------------------------------------------------------


def complete_class(
    db: Session, settings: Settings, user: User, course: Course, cls: CourseClass
) -> None:
    if cls.status == ClassStatus.completed:
        return
    if cls.current_version_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This class hasn't been prepared yet")
    version = db.get_one(ClassVersion, cls.current_version_id)
    apply_change(
        db,
        cls,
        {"status": ClassStatus.completed},
        actor="user",
        reason="Completed by the learner",
        log=False,
    )
    topic = db.get_one(Topic, cls.topic_id)
    db.add(
        EngagementEvent(
            user_id=user.id,
            course_id=course.id,
            type=EngagementType.session,
            minutes=float(settings.class_minutes),
            ref=f"classes:{cls.id}",
        )
    )
    hw = version.content.get("homework")
    if hw:
        create_versioned(
            db,
            Homework(
                course_id=course.id,
                topic_id=topic.id,
                title=hw["title"],
                due_on=user_today(user) + timedelta(days=int(hw.get("due_in_days") or 2)),
                status=HomeworkStatus.not_started,
            ),
            actor="author",
            reason=f"Homework from class '{cls.title}'",
            log=False,
        )
    db.commit()


def set_homework_status(
    db: Session, course: Course, homework_id: uuid.UUID, new: HomeworkStatus
) -> Homework:
    hw = db.get(Homework, homework_id)
    if hw is None or hw.course_id != course.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Homework not found")
    apply_change(db, hw, {"status": new}, actor="user", reason="Updated by the learner", log=False)
    db.commit()
    return hw


# --- reviews ------------------------------------------------------------------------------


def due_reviews(db: Session, user: User, course: Course, limit: int = 20) -> list[uuid.UUID]:
    rows = db.execute(
        select(ReviewCard.item_id, Topic.id)
        .join(Item, Item.id == ReviewCard.item_id)
        .join(Objective, Objective.id == Item.objective_id)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Milestone, Milestone.id == Topic.milestone_id)
        .where(
            ReviewCard.user_id == user.id,
            Milestone.course_id == course.id,
            ReviewCard.due <= datetime.now(UTC),
        )
        .order_by(ReviewCard.due)
        .limit(limit)
    ).all()
    return [r[0] for r in interleave(list(rows), lambda r: r[1]) if r[0] is not None]


def due_review_count(db: Session, user: User, course: Course) -> int:
    return int(
        db.scalar(
            select(func.count(ReviewCard.id)).where(
                ReviewCard.user_id == user.id,
                ReviewCard.item_id.in_(_course_items(course.id)),
                ReviewCard.due <= datetime.now(UTC),
            )
        )
        or 0
    )


# --- mistakes journal ---------------------------------------------------------------------


def mistakes(db: Session, user: User, course: Course, limit: int = 100) -> list[dict[str, Any]]:
    rows = db.execute(
        select(Mistake, Attempt, Item, Objective)
        .join(Attempt, Attempt.id == Mistake.attempt_id)
        .join(Item, Item.id == Attempt.item_id)
        .join(Objective, Objective.id == Mistake.objective_id)
        .where(Attempt.user_id == user.id, Item.id.in_(_course_items(course.id)))
        .order_by(Mistake.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(m.id),
            "misconception": m.misconception_tag,
            "objective": o.statement,
            "prompt": i.prompt,
            "kind": i.kind,
            "options": i.answer_spec.get("options"),
            "your_answer": a.response.get("value"),
            **reveal(i.kind, i.answer_spec),
            "created_at": m.created_at.isoformat(),
            "resolved_at": m.resolved_at.isoformat() if m.resolved_at else None,
        }
        for m, a, i, o in rows
    ]


# --- weekly progress and journal ----------------------------------------------------------


def sessions_this_week(db: Session, user: User, course: Course) -> int:
    start = week_start(user_today(user))
    since = datetime.combine(start, datetime.min.time(), ZoneInfo(user.timezone))
    return int(
        db.scalar(
            select(func.count(EngagementEvent.id)).where(
                EngagementEvent.user_id == user.id,
                EngagementEvent.course_id == course.id,
                EngagementEvent.type == EngagementType.session,
                EngagementEvent.created_at >= since,
            )
        )
        or 0
    )


def add_journal_entry(
    db: Session, user: User, course: Course, prompt: str | None, body: str
) -> JournalEntry:
    entry = JournalEntry(course_id=course.id, prompt=prompt, body=body.strip())
    db.add(entry)
    db.add(
        EngagementEvent(
            user_id=user.id, course_id=course.id, type=EngagementType.journal, ref="journal"
        )
    )
    db.commit()
    return entry
