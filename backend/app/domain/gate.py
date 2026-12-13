"""Gate exam and capstone: the Examiner's output, code checks and scoring.

The Examiner sets the exam from the milestone's objectives only. Questions are
marked by code; written answers and the capstone are marked per criterion
against a rubric fixed when the exam was set, and the totals are computed here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.domain.class_content import ItemDraft, check_item


class Criterion(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    descriptor: str = Field(min_length=1, description="What full marks looks like")
    points: int = Field(ge=1, le=20)


class WrittenQuestion(BaseModel):
    objective: int = Field(ge=1, description="1-based objective number")
    prompt: str = Field(min_length=1)
    criteria: list[Criterion] = Field(min_length=1, max_length=5)


class GateExamDraft(BaseModel):
    items: list[ItemDraft] = Field(min_length=1, max_length=60)
    written: list[WrittenQuestion] = Field(min_length=1, max_length=4)
    capstone_rubric: list[Criterion] = Field(min_length=3, max_length=6)


class CriterionMark(BaseModel):
    criterion: str
    points: float = Field(ge=0)
    comment: str = Field(min_length=1, max_length=600)


class Marks(BaseModel):
    marks: list[CriterionMark]
    summary: str = Field(min_length=1, max_length=1200, description="Feedback for the learner")


@dataclass
class ExamCheck:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_exam(
    draft: GateExamDraft, objective_topics: list[int], *, min_items: int = 10
) -> ExamCheck:
    """`objective_topics[i]` is the topic number of objective i + 1."""
    check = ExamCheck()
    n = len(objective_topics)
    for i, item in enumerate(draft.items, start=1):
        check.errors += check_item(item, n, f"question {i}")
    for i, w in enumerate(draft.written, start=1):
        if w.objective > n:
            check.errors.append(f"written question {i}: objective {w.objective} does not exist")
        names = [c.name.strip().lower() for c in w.criteria]
        if len(set(names)) != len(names):
            check.errors.append(f"written question {i}: criterion names must be distinct")
    caps = [c.name.strip().lower() for c in draft.capstone_rubric]
    if len(set(caps)) != len(caps):
        check.errors.append("capstone rubric: criterion names must be distinct")
    if len(draft.items) < min_items:
        check.errors.append(f"the exam needs at least {min_items} marked-by-code questions")
    covered = {
        objective_topics[o - 1]
        for o in [*(i.objective for i in draft.items), *(w.objective for w in draft.written)]
        if 1 <= o <= n
    }
    missing = sorted(set(objective_topics) - covered)
    if missing:
        check.errors.append(f"topics with no question: {missing}")
    return check


def score_marks(criteria: list[dict[str, Any]], marks: Marks) -> dict[str, Any]:
    """Points per criterion, clamped to the rubric; unknown criteria ignored, missing = 0."""
    given = {m.criterion.strip().lower(): m for m in marks.marks}
    rows = []
    for c in criteria:
        m = given.get(c["name"].strip().lower())
        pts = min(float(m.points), float(c["points"])) if m else 0.0
        rows.append(
            {
                "criterion": c["name"],
                "points": pts,
                "max": c["points"],
                "comment": m.comment if m else "Not addressed.",
            }
        )
    got = sum(r["points"] for r in rows)
    total = sum(r["max"] for r in rows)
    return {"criteria": rows, "points": got, "max": total, "summary": marks.summary}


def exam_score(
    auto_right: int, auto_total: int, written_points: float, written_max: float
) -> float:
    total = auto_total + written_max
    return round((auto_right + written_points) / total, 4) if total else 0.0


def passed(score: float, threshold: float) -> bool:
    return score >= threshold - 1e-9
