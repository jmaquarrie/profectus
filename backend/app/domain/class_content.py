"""Class content: the Author's and Examiner's structured output, code checks and rendering.

Separation of duties: the Author writes the material, worked example, practice
activity and homework; the Examiner writes the check items from the objectives
alone. Answers are marked by code. Every number the learner sees comes from
`app.domain.calc` evaluating a formula, never from LLM prose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.domain.calc import CalcError, check_names, evaluate, fill, format_number, placeholders

# Activity formats the class page can render today. Others in the asset library
# arrive with their generators in later phases.
# Keys come from the asset library (app/assets/catalogue.py).
RENDERABLE_ACTIVITIES = {
    "quiz_mcq": "Multiple-choice practice",
    "numeric_problem": "Numeric problems (answers computed by code)",
    "spot_the_error": "Spot the error (show a statement or step; ask what is wrong)",
    "flashcards": "Flashcards (front and back; they join your spaced-repetition reviews)",
}


# --- items (shared by the practice activity and the Examiner's check) ----------------


class McqItem(BaseModel):
    kind: Literal["mcq"] = "mcq"
    objective: int = Field(ge=1, description="1-based number of the objective this tests")
    prompt: str = Field(min_length=1)
    options: list[str] = Field(min_length=2, max_length=5)
    correct_index: int = Field(ge=0)
    misconceptions: list[str | None] = Field(
        default_factory=list,
        description="Per option: the misconception behind choosing it (null if correct)",
    )
    explanation: str = Field(min_length=1)


class NumericItem(BaseModel):
    kind: Literal["numeric"] = "numeric"
    objective: int = Field(ge=1)
    prompt: str = Field(min_length=1, description="Wording with {name} placeholders for the values")
    values: dict[str, float] = Field(default_factory=dict)
    formula: str = Field(min_length=1, description="Arithmetic over the value names")
    decimals: int = Field(default=2, ge=0, le=6)
    unit: str | None = None
    tolerance: float = Field(default=0.01, ge=0, le=0.1, description="Relative tolerance")
    misconception: str | None = Field(
        default=None, description="The usual error behind a wrong answer"
    )
    explanation: str = Field(min_length=1, description="Method in words, no computed numbers")


ItemDraft = Annotated[McqItem | NumericItem, Field(discriminator="kind")]


class FlashCard(BaseModel):
    objective: int = Field(ge=1)
    front: str = Field(min_length=1)
    back: str = Field(min_length=1)


# --- Author output ------------------------------------------------------------------


class SourceRef(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=1, max_length=2000)


class Section(BaseModel):
    heading: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, description="Plain paragraphs; '- ' bullets; **bold** allowed")
    sources: list[int] = Field(description="1-based numbers of the sources this section draws on")


class WorkedStep(BaseModel):
    text: str = Field(min_length=1, description="What this step does and why")
    calc: str | None = Field(
        default=None, description="Optional formula over given values and earlier step names"
    )
    name: str | None = Field(default=None, description="Name for this step's result, usable later")
    unit: str | None = None
    decimals: int = Field(default=2, ge=0, le=6)


class WorkedExample(BaseModel):
    title: str = Field(min_length=1)
    scenario: str = Field(
        min_length=1, description="The problem, with {name} placeholders for given values"
    )
    given: dict[str, float] = Field(default_factory=dict)
    steps: list[WorkedStep] = Field(min_length=1, max_length=10)
    takeaway: str = Field(min_length=1)


class Activity(BaseModel):
    asset_type_key: str
    title: str = Field(min_length=1)
    instructions: str = Field(min_length=1)
    items: list[ItemDraft] = Field(default_factory=list, max_length=8)
    cards: list[FlashCard] = Field(default_factory=list, max_length=12)


class HomeworkDraft(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    instructions: str = Field(min_length=1)
    due_in_days: int = Field(default=2, ge=1, le=7)


class ClassMaterial(BaseModel):
    summary: str = Field(min_length=1, max_length=400)
    sources: list[SourceRef] = Field(min_length=1, max_length=10)
    sections: list[Section] = Field(min_length=1, max_length=8)
    worked_example: WorkedExample | None = None
    activity: Activity
    homework: HomeworkDraft | None = None


# --- Examiner output ----------------------------------------------------------------


class ClassCheck(BaseModel):
    items: list[ItemDraft] = Field(min_length=1, max_length=8)


# --- checks -------------------------------------------------------------------------


@dataclass
class ContentCheck:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _is_http(url: str) -> bool:
    return url.startswith(("https://", "http://"))


def check_item(item: McqItem | NumericItem, n_objectives: int, label: str) -> list[str]:
    errs: list[str] = []
    if item.objective > n_objectives:
        errs.append(f"{label}: objective {item.objective} does not exist (1-{n_objectives})")
    if isinstance(item, McqItem):
        if item.correct_index >= len(item.options):
            errs.append(f"{label}: correct_index is outside the options")
        if len({o.strip().lower() for o in item.options}) != len(item.options):
            errs.append(f"{label}: options must be distinct")
        if item.misconceptions and len(item.misconceptions) != len(item.options):
            errs.append(f"{label}: give one misconception entry per option (or none)")
    else:
        errs += [f"{label}: {e}" for e in check_names(item.values)]
        missing = placeholders(item.prompt) - set(item.values)
        if missing:
            errs.append(f"{label}: prompt uses undefined values {sorted(missing)}")
        try:
            evaluate(item.formula, item.values)
        except CalcError as e:
            errs.append(f"{label}: formula does not evaluate ({e})")
    return errs


def check_worked_example(we: WorkedExample) -> list[str]:
    errs = [f"worked example: {e}" for e in check_names(we.given)]
    missing = placeholders(we.scenario) - set(we.given)
    if missing:
        errs.append(f"worked example: scenario uses undefined values {sorted(missing)}")
    try:
        render_worked_example(we)
    except CalcError as e:
        errs.append(f"worked example: {e}")
    return errs


def check_material(
    material: ClassMaterial, n_objectives: int, allowed_activities: set[str]
) -> ContentCheck:
    check = ContentCheck()
    n_sources = len(material.sources)
    for i, s in enumerate(material.sources, start=1):
        if not _is_http(s.url):
            check.errors.append(f"source {i} needs an http(s) URL")
    for sec in material.sections:
        if not sec.sources:
            check.errors.append(f"section '{sec.heading}' cites no source")
        bad = [n for n in sec.sources if not 1 <= n <= n_sources]
        if bad:
            check.errors.append(f"section '{sec.heading}' cites unknown sources {bad}")
    if material.worked_example:
        check.errors += check_worked_example(material.worked_example)
    act = material.activity
    if act.asset_type_key not in allowed_activities:
        check.errors.append(
            f"activity type {act.asset_type_key!r} is not available; use one of "
            + ", ".join(sorted(allowed_activities))
        )
    if act.asset_type_key == "flashcards":
        if len(act.cards) < 3:
            check.errors.append("a flashcards activity needs at least 3 cards")
        check.errors += [
            f"card {i}: objective {c.objective} does not exist"
            for i, c in enumerate(act.cards, start=1)
            if c.objective > n_objectives
        ]
    elif len(act.items) < 2:
        check.errors.append("the activity needs at least 2 questions")
    for i, item in enumerate(act.items, start=1):
        check.errors += check_item(item, n_objectives, f"activity question {i}")
    if material.worked_example is None:
        check.warnings.append("no worked example")
    return check


def check_check(check_draft: ClassCheck, n_objectives: int) -> ContentCheck:
    check = ContentCheck()
    for i, item in enumerate(check_draft.items, start=1):
        check.errors += check_item(item, n_objectives, f"check question {i}")
    covered = {it.objective for it in check_draft.items}
    if len(check_draft.items) < min(3, n_objectives * 2):
        check.errors.append("the check needs at least 3 questions")
    uncovered = [n for n in range(1, n_objectives + 1) if n not in covered]
    if uncovered:
        check.warnings.append(f"objectives not checked: {uncovered}")
    return check


# --- rendering (numbers computed here) ------------------------------------------------


_NAME_IN_FORMULA = re.compile(r"\b([a-z_][a-z0-9_]*)\b(?!\s*\()")


def with_unit(number: str, unit: str | None) -> str:
    if not unit:
        return number
    return f"{number}{unit}" if unit in ("%", "‰") else f"{number} {unit}"


def working(formula: str, names: dict[str, float]) -> str:
    """The formula with each name replaced by its (code-formatted) value."""

    def sub(m: re.Match[str]) -> str:
        name = m.group(1)
        return format_number(names[name]) if name in names else name

    text = _NAME_IN_FORMULA.sub(sub, formula)
    # Multiplication and division signs, as the learner would write them.
    return text.replace("**", "^").replace("*", "\u00d7").replace("/", "\u00f7")


def render_worked_example(we: WorkedExample) -> dict[str, Any]:
    names: dict[str, float] = dict(we.given)
    steps: list[dict[str, Any]] = []
    for i, step in enumerate(we.steps, start=1):
        out: dict[str, Any] = {"text": step.text}
        if step.calc:
            try:
                value = evaluate(step.calc, names)
            except CalcError as e:
                raise CalcError(f"step {i}: {e}") from None
            if step.name:
                names[step.name] = value
            out.update(
                calc=step.calc,
                working=working(step.calc, names),
                result=value,
                display=with_unit(format_number(value, step.decimals), step.unit),
            )
        steps.append(out)
    return {
        "title": we.title,
        "scenario": fill(we.scenario, we.given),
        "steps": steps,
        "takeaway": we.takeaway,
    }


def flashcard_spec(card: FlashCard) -> tuple[str, dict[str, Any], bool]:
    return card.front, {"back": card.back}, False


def answer_spec(item: McqItem | NumericItem) -> tuple[str, dict[str, Any], bool]:
    """(prompt shown to the learner, answer spec stored on the Item, generated_by_code)."""
    if isinstance(item, McqItem):
        return (
            item.prompt,
            {
                "options": item.options,
                "correct_index": item.correct_index,
                "misconceptions": item.misconceptions or [None] * len(item.options),
                "explanation": item.explanation,
            },
            False,
        )
    answer = evaluate(item.formula, item.values)
    return (
        fill(item.prompt, item.values),
        {
            "values": item.values,
            "formula": item.formula,
            "answer": answer,
            "decimals": item.decimals,
            "unit": item.unit,
            "tolerance": item.tolerance,
            "misconception": item.misconception,
            "explanation": item.explanation,
        },
        True,
    )


def public_item(kind: str, prompt: str, spec: dict[str, Any]) -> dict[str, Any]:
    """What the learner sees before answering: no key."""
    out: dict[str, Any] = {"kind": kind, "prompt": prompt}
    if kind == "mcq":
        out["options"] = spec["options"]
    elif kind == "numeric":
        out["unit"] = spec.get("unit")
    return out


def reveal(kind: str, spec: dict[str, Any]) -> dict[str, Any]:
    """The answer and explanation, shown after the learner has answered."""
    if kind == "mcq":
        return {"correct_index": spec["correct_index"], "explanation": spec["explanation"]}
    if kind == "flashcard":
        return {"back": spec["back"]}
    shown = format_number(spec["answer"], spec.get("decimals"))
    return {
        "answer": spec["answer"],
        "display": with_unit(shown, spec.get("unit")),
        "explanation": spec["explanation"],
    }


@dataclass
class Marking:
    correct: bool
    dont_know: bool
    misconception: str | None


def mark(kind: str, spec: dict[str, Any], response: Any) -> Marking:
    """Mark a response by code. `None` means "I don't know"."""
    if response is None:
        return Marking(False, True, None)
    if kind == "flashcard":  # self-marked: did the learner recall the back?
        return Marking(response is True, False, None)
    if kind == "mcq":
        try:
            choice = int(response)
        except (TypeError, ValueError):
            return Marking(False, False, None)
        ok = choice == spec["correct_index"]
        mis = spec.get("misconceptions") or []
        return Marking(ok, False, None if ok or choice >= len(mis) or choice < 0 else mis[choice])
    if kind == "numeric":
        try:
            value = float(str(response).replace(",", "").strip())
        except ValueError:
            return Marking(False, False, None)
        answer = float(spec["answer"])
        tol = float(spec.get("tolerance") or 0.0)
        # Accept the rounded value the learner was asked for, or anything within tolerance.
        rounded = round(answer, int(spec.get("decimals") or 0))
        ok = abs(value - answer) <= max(abs(answer) * tol, 1e-9) or abs(value - rounded) <= 1e-9
        return Marking(ok, False, None if ok else spec.get("misconception"))
    raise ValueError(f"unknown item kind {kind!r}")
