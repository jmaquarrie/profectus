"""The milestone gate: the Examiner's exam and the capstone, unlocked at the mastery threshold.

- set_exam: the Examiner writes the exam from the objectives only (one repair round).
- submit_exam: questions marked by code; written answers marked per criterion by the
  Examiner against the rubric fixed when the exam was set; totals computed by code.
- submit_capstone: the capstone marked against its fixed rubric the same way.
- Both at or above the threshold: the milestone is passed (versioned, in the changelog).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.class_content import answer_spec, mark, public_item, reveal
from app.domain.gate import (
    GateExamDraft,
    Marks,
    check_exam,
    exam_score,
    passed,
    score_marks,
)
from app.domain.versioning import apply_change, create_versioned, record_change
from app.llm.client import LLMClient
from app.models import Course, GateExam, Milestone, Objective, Topic
from app.models.enums import GateExamStatus, MilestoneStatus

ACTOR = "examiner"
MIN_ITEMS, MAX_ITEMS = 15, 40


def _milestone(db: Session, course: Course) -> Milestone:
    if course.current_milestone_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This course has no milestone yet")
    return db.get_one(Milestone, course.current_milestone_id)


def latest_exam(db: Session, milestone: Milestone) -> GateExam | None:
    return db.scalars(
        select(GateExam)
        .where(GateExam.milestone_id == milestone.id)
        .order_by(GateExam.created_at.desc(), GateExam.id)
        .limit(1)
    ).first()


def _objectives(db: Session, milestone: Milestone) -> list[tuple[Objective, Topic]]:
    rows = db.execute(
        select(Objective, Topic)
        .join(Topic, Topic.id == Objective.topic_id)
        .where(Topic.milestone_id == milestone.id)
        .order_by(Topic.order, Objective.order)
    )
    return [(o, t) for o, t in rows]


def unlocked(milestone: Milestone, settings: Settings) -> bool:
    return passed(milestone.mastery_pct, settings.mastery_threshold)


def set_exam(db: Session, llm: LLMClient, settings: Settings, course: Course) -> GateExam:
    milestone = _milestone(db, course)
    if not unlocked(milestone, settings):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"The gate exam unlocks at {round(settings.mastery_threshold * 100)}% mastery",
        )
    current = latest_exam(db, milestone)
    if current is not None and current.status == GateExamStatus.ready:
        return current  # already set and not yet sat
    if current is not None and (current.result or {}).get("exam", {}).get("passed"):
        raise HTTPException(status.HTTP_409_CONFLICT, "You've already passed this exam")
    pairs = _objectives(db, milestone)
    objectives = [
        {
            "statement": o.statement,
            "bloom_level": o.bloom_level.value,
            "topic": t.title,
            "topic_number": t.order,
        }
        for o, t in pairs
    ]
    capstone = (current.capstone_brief if current else None) or "Not set"
    base = {
        "goal": course.goal,
        "level_from": milestone.level_from.value,
        "level_to": milestone.level_to.value,
        "threshold_pct": round(settings.mastery_threshold * 100),
        "min_items": max(MIN_ITEMS, len({t.order for _, t in pairs})),
        "max_items": MAX_ITEMS,
        "objectives": objectives,
        "capstone_brief": capstone,
    }
    milestone_id, course_id = milestone.id, course.id
    db.commit()

    problems: list[str] = []
    for _attempt in range(2):
        draft = llm.structured(
            "gate/set",
            GateExamDraft,
            variables={**base, "problems": problems},
            actor=ACTOR,
            course_id=course_id,
            max_tokens=32000,
        )
        check = check_exam(draft, [t.order for _, t in pairs], min_items=MIN_ITEMS)
        if check.ok:
            break
        problems = check.errors
    else:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The exam didn't pass its checks after a retry, so it wasn't set ("
            + "; ".join(problems[:5])
            + ").",
        )

    obj_ids = [str(o.id) for o, _ in pairs]
    items = []
    for i, it in enumerate(draft.items, start=1):
        prompt, spec, by_code = answer_spec(it)
        items.append(
            {
                "id": f"q{i}",
                "kind": it.kind,
                "objective_id": obj_ids[it.objective - 1],
                "prompt": prompt,
                "spec": spec,
                "generated_by_code": by_code,
            }
        )
    rubric = {
        "written": [
            {
                "id": f"w{i}",
                "objective_id": obj_ids[w.objective - 1],
                "prompt": w.prompt,
                "criteria": [c.model_dump() for c in w.criteria],
            }
            for i, w in enumerate(draft.written, start=1)
        ],
        "capstone": [c.model_dump() for c in draft.capstone_rubric],
    }
    reason = "Mastery reached the threshold; exam set from the objectives only"
    if current is not None and not current.items:
        exam = current  # the placeholder created with the plan
        apply_change(
            db,
            exam,
            {"items": items, "rubric": rubric, "status": GateExamStatus.ready},
            actor=ACTOR,
            reason=reason,
            log=False,
        )
    else:
        exam = create_versioned(
            db,
            GateExam(
                milestone_id=milestone_id,
                capstone_brief=current.capstone_brief if current else None,
                items=items,
                rubric=rubric,
                status=GateExamStatus.ready,
                # A capstone already marked carries over to the retake.
                result={
                    k: v
                    for k, v in ((current.result or {}) if current else {}).items()
                    if k in ("capstone", "capstone_attempts")
                },
            ),
            actor=ACTOR,
            reason=reason if current is None else "Retake: a new exam",
            log=False,
        )
    record_change(
        db,
        summary=f"Gate exam set: {len(items)} questions and {len(rubric['written'])} written",
        reason=reason,
        actor=ACTOR,
        ref=f"gate_exams:{exam.id}",
        course_id=course_id,
        version=exam.version,
    )
    db.commit()
    return exam


def _mark_written(
    llm: LLMClient, course_id: uuid.UUID, task: str, criteria: list[dict[str, Any]], answer: str
) -> dict[str, Any]:
    if not answer.strip():
        rows = [
            {"criterion": c["name"], "points": 0.0, "max": c["points"], "comment": "No answer."}
            for c in criteria
        ]
        return {"criteria": rows, "points": 0.0, "max": sum(c["points"] for c in criteria),
                "summary": "No answer was given."}  # fmt: skip
    marks = llm.structured(
        "gate/mark",
        Marks,
        variables={"task": task, "criteria": criteria, "answer": answer},
        actor=ACTOR,
        course_id=course_id,
        max_tokens=4000,
    )
    return score_marks(criteria, marks)


def _maybe_pass(db: Session, settings: Settings, course: Course, exam: GateExam) -> None:
    result = exam.result or {}
    exam_ok = result.get("exam", {}).get("passed")
    cap_ok = result.get("capstone", {}).get("passed")
    if not (exam_ok and cap_ok):
        return
    milestone = db.get_one(Milestone, exam.milestone_id)
    if milestone.status == MilestoneStatus.passed:
        return
    reason = (
        f"Gate exam {round(result['exam']['score'] * 100)}% and capstone "
        f"{round(result['capstone']['score'] * 100)}%, both at or above "
        f"{round(settings.mastery_threshold * 100)}%"
    )
    apply_change(db, exam, {"status": GateExamStatus.marked, "marked_by": ACTOR}, actor=ACTOR,
                 reason=reason, log=False)  # fmt: skip
    apply_change(
        db,
        milestone,
        {"status": MilestoneStatus.passed},
        actor=ACTOR,
        reason=reason,
        summary=f"Milestone {milestone.order} passed",
        course_id=course.id,
    )


def submit_exam(
    db: Session,
    llm: LLMClient,
    settings: Settings,
    course: Course,
    answers: dict[str, Any],
    written: dict[str, str],
) -> GateExam:
    milestone = _milestone(db, course)
    exam = latest_exam(db, milestone)
    if exam is None or exam.status != GateExamStatus.ready:
        raise HTTPException(status.HTTP_409_CONFLICT, "There's no exam waiting to be sat")
    exam_id, course_id = exam.id, course.id
    item_results = []
    right = 0
    for it in exam.items:
        m = mark(it["kind"], it["spec"], answers.get(it["id"]))
        right += int(m.correct)
        item_results.append(
            {
                "id": it["id"],
                "response": answers.get(it["id"]),
                "correct": m.correct,
                **reveal(it["kind"], it["spec"]),
            }
        )
    written_q = exam.rubric.get("written", [])
    db.commit()  # marking written answers calls Hermes

    written_results = [
        {"id": w["id"], "answer": written.get(w["id"], ""),
         **_mark_written(llm, course_id, w["prompt"], w["criteria"], written.get(w["id"], ""))}
        for w in written_q
    ]  # fmt: skip
    score = exam_score(
        right,
        len(item_results),
        sum(w["points"] for w in written_results),
        sum(w["max"] for w in written_results),
    )
    exam = db.get_one(GateExam, exam_id)
    course = db.get_one(Course, course_id)
    result = dict(exam.result or {})
    result["exam"] = {
        "score": score,
        "passed": passed(score, settings.mastery_threshold),
        "right": right,
        "total": len(item_results),
        "items": item_results,
        "written": written_results,
        "sat_at": datetime.now(UTC).isoformat(),
    }
    apply_change(
        db,
        exam,
        {"result": result, "status": GateExamStatus.sat, "marked_by": ACTOR},
        actor=ACTOR,
        reason="Exam sat and marked",
        summary=f"Gate exam marked: {round(score * 100)}%"
        + (" (passed)" if result["exam"]["passed"] else " (not yet passed)"),
        course_id=course_id,
    )
    _maybe_pass(db, settings, course, exam)
    db.commit()
    return exam


def submit_capstone(
    db: Session, llm: LLMClient, settings: Settings, course: Course, text: str
) -> GateExam:
    milestone = _milestone(db, course)
    exam = latest_exam(db, milestone)
    if exam is None or not exam.rubric.get("capstone"):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The capstone rubric is set with the gate exam; set it first"
        )
    exam_id, course_id = exam.id, course.id
    criteria = exam.rubric["capstone"]
    task = exam.capstone_brief or "The milestone capstone"
    db.commit()

    marked = _mark_written(llm, course_id, task, criteria, text)
    score = round(marked["points"] / marked["max"], 4) if marked["max"] else 0.0
    exam = db.get_one(GateExam, exam_id)
    course = db.get_one(Course, course_id)
    result = dict(exam.result or {})
    attempts = list(result.get("capstone_attempts", []))
    if "capstone" in result:
        attempts.append(result["capstone"])
    result["capstone"] = {
        "score": score,
        "passed": passed(score, settings.mastery_threshold),
        "submission": text,
        **marked,
        "submitted_at": datetime.now(UTC).isoformat(),
    }
    result["capstone_attempts"] = attempts
    apply_change(
        db,
        exam,
        {"result": result},
        actor=ACTOR,
        reason="Capstone submitted and marked against the rubric",
        summary=f"Capstone marked: {round(score * 100)}%",
        course_id=course_id,
    )
    _maybe_pass(db, settings, course, exam)
    db.commit()
    return exam


def gate_view(db: Session, settings: Settings, course: Course) -> dict[str, Any]:
    milestone = _milestone(db, course)
    exam = latest_exam(db, milestone)
    result = (exam.result if exam else None) or {}
    view: dict[str, Any] = {
        "milestone_order": milestone.order,
        "milestone_status": milestone.status.value,
        "mastery_pct": milestone.mastery_pct,
        "threshold": settings.mastery_threshold,
        "unlocked": unlocked(milestone, settings),
        "capstone_brief": exam.capstone_brief if exam else None,
        "exam": None,
        "capstone_rubric": (exam.rubric or {}).get("capstone") if exam else None,
        "capstone": result.get("capstone"),
    }
    if exam is not None and exam.items:
        sat = "exam" in result
        view["exam"] = {
            "id": str(exam.id),
            "status": exam.status.value,
            "items": [
                {"id": it["id"], **public_item(it["kind"], it["prompt"], it["spec"])}
                for it in exam.items
            ],
            "written": [
                {"id": w["id"], "prompt": w["prompt"], "criteria": w["criteria"]}
                for w in exam.rubric.get("written", [])
            ],
            "result": result.get("exam") if sat else None,
        }
    return view
