from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.calc import CalcError, evaluate, fill, format_number
from app.domain.class_content import (
    RENDERABLE_ACTIVITIES,
    Activity,
    ClassCheck,
    ClassMaterial,
    McqItem,
    NumericItem,
    Section,
    SourceRef,
    WorkedExample,
    WorkedStep,
    answer_spec,
    check_check,
    check_material,
    mark,
    public_item,
    render_worked_example,
    reveal,
)
from app.domain.mastery import gate_unlocked, mean_mastery, objective_mastery
from app.domain.review import CardState, interleave, review

# --- calculator ------------------------------------------------------------------


def test_calc_evaluates_formulas_with_names() -> None:
    assert evaluate("a * b / 100", {"a": 250, "b": 8}) == 20
    assert evaluate("round(x / 3, 2)", {"x": 10}) == 3.33
    assert evaluate("-(2 ** 3) + max(1, 4) % 3") == -7


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os')",
        "a.b",
        "x if 1 else 2",
        "[1, 2]",
        "1 / 0",
        "10 ** 1000",
        "unknown + 1",
        "open('f')",
        "True + 1",
        "",
    ],
)
def test_calc_rejects_anything_unsafe_or_invalid(expr: str) -> None:
    with pytest.raises(CalcError):
        evaluate(expr, {"a": 1})


def test_number_formatting_is_british_and_tidy() -> None:
    assert format_number(1234567) == "1,234,567"
    assert format_number(1234.5) == "1,234.50"
    assert format_number(0.1234, 3) == "0.123"
    assert format_number(-0.0001, 2) == "0"
    assert fill("{a} items at {b} each", {"a": 3, "b": 2.5}) == "3 items at 2.50 each"


# --- class content checks ------------------------------------------------------------


def _mcq(objective: int = 1, **kw: object) -> McqItem:
    base: dict[str, object] = {
        "objective": objective,
        "prompt": "Which is right?",
        "options": ["Right", "Wrong A", "Wrong B"],
        "correct_index": 0,
        "misconceptions": [None, "Confuses A with the answer", "Mixes up B"],
        "explanation": "Because.",
    }
    base.update(kw)
    return McqItem.model_validate(base)


def _numeric(**kw: object) -> NumericItem:
    base: dict[str, object] = {
        "objective": 1,
        "prompt": "Take {a} and add {b}. What do you get?",
        "values": {"a": 1200, "b": 34.5},
        "formula": "a + b",
        "decimals": 1,
        "misconception": "Subtracted instead of adding",
        "explanation": "Add the two values.",
    }
    base.update(kw)
    return NumericItem.model_validate(base)


def _material(**kw: object) -> ClassMaterial:
    base: dict[str, object] = {
        "summary": "Today's idea.",
        "sources": [{"title": "Source one", "url": "https://example.org/one"}],
        "sections": [{"heading": "Idea", "body": "Text.", "sources": [1]}],
        "worked_example": {
            "title": "Example",
            "scenario": "Start with {a} and {b}.",
            "given": {"a": 10, "b": 4},
            "steps": [
                {"text": "Multiply", "calc": "a * b", "name": "product", "decimals": 0},
                {"text": "Halve it", "calc": "product / 2", "decimals": 0},
                {"text": "Reflect on what that means"},
            ],
            "takeaway": "Multiply then halve.",
        },
        "activity": {
            "asset_type_key": "quiz_mcq",
            "title": "Practice",
            "instructions": "Answer these.",
            "items": [_mcq().model_dump(), _numeric().model_dump()],
        },
        "homework": {"title": "Try it", "instructions": "Do it again.", "due_in_days": 2},
    }
    base.update(kw)
    return ClassMaterial.model_validate(base)


def test_good_material_passes_checks() -> None:
    check = check_material(_material(), 2, set(RENDERABLE_ACTIVITIES))
    assert check.ok, check.errors


def test_material_checks_catch_uncited_or_broken_content() -> None:
    m = _material()
    m.sections.append(Section(heading="Uncited", body="x", sources=[]))
    m.sections.append(Section(heading="Bad ref", body="x", sources=[7]))
    m.sources.append(SourceRef(title="Not a link", url="ftp://nope"))
    assert m.worked_example is not None
    m.worked_example.steps.append(WorkedStep(text="Broken", calc="missing * 2"))
    m.activity = Activity(
        asset_type_key="slides", title="x", instructions="x", items=[_mcq(objective=5)]
    )
    errors = " | ".join(check_material(m, 2, set(RENDERABLE_ACTIVITIES)).errors)
    for fragment in [
        "'Uncited' cites no source",
        "unknown sources [7]",
        "source 2 needs an http(s) URL",
        "step 4: unknown name 'missing'",
        "'slides' is not available",
        "at least 2 questions",
        "objective 5 does not exist",
    ]:
        assert fragment in errors


def test_item_checks() -> None:
    bad = [
        _mcq(correct_index=3),
        _mcq(options=["Same", "same", "Other"]),
        _mcq(misconceptions=[None]),
        _numeric(prompt="Uses {c}"),
        _numeric(formula="a / (b - b)"),
    ]
    errors = " | ".join(check_check(ClassCheck(items=bad), 1).errors)
    for fragment in [
        "correct_index is outside",
        "must be distinct",
        "one misconception entry per option",
        "undefined values ['c']",
        "division by zero",
    ]:
        assert fragment in errors


def test_check_needs_enough_questions_and_warns_on_gaps() -> None:
    check = check_check(ClassCheck(items=[_mcq(), _mcq()]), 2)
    assert "at least 3 questions" in check.errors[0]
    assert check.warnings == ["objectives not checked: [2]"]


def test_worked_example_numbers_come_from_code() -> None:
    we = WorkedExample.model_validate(_material().model_dump()["worked_example"])
    out = render_worked_example(we)
    assert out["scenario"] == "Start with 10 and 4."
    assert [s.get("display") for s in out["steps"]] == ["40", "20", None]
    assert [s.get("working") for s in out["steps"]] == ["10 \u00d7 4", "40 ÷ 2", None]


def test_numeric_item_answer_is_computed_and_marked_by_code() -> None:
    prompt, spec, by_code = answer_spec(_numeric())
    assert by_code and prompt == "Take 1,200 and add 34.50. What do you get?"
    assert spec["answer"] == 1234.5
    assert "answer" not in public_item("numeric", prompt, spec)
    assert reveal("numeric", spec)["display"] == "1,234.5"
    assert mark("numeric", spec, "1,234.5").correct
    assert mark("numeric", spec, 1240).correct  # within 1%
    wrong = mark("numeric", spec, 1165.5)
    assert not wrong.correct and wrong.misconception == "Subtracted instead of adding"
    assert not mark("numeric", spec, "abc").correct


def test_mcq_marking_tags_the_misconception() -> None:
    _, spec, _ = answer_spec(_mcq())
    assert "correct_index" not in public_item("mcq", "q", spec)
    assert mark("mcq", spec, 0).correct
    assert mark("mcq", spec, 2).misconception == "Mixes up B"
    dont_know = mark("mcq", spec, None)
    assert dont_know.dont_know and not dont_know.correct
    assert mark("flashcard", {"back": "b"}, True).correct


# --- mastery and reviews ----------------------------------------------------------------


def test_mastery_needs_recent_evidence() -> None:
    assert objective_mastery([]) == 0
    assert objective_mastery([True]) == pytest.approx(1 / 3, abs=1e-3)
    assert objective_mastery([True, True, True]) == 1
    # recent answers count more than old ones
    assert objective_mastery([False, True, True]) > objective_mastery([True, True, False])
    assert mean_mastery([1, 0.5, 0]) == 0.5
    assert gate_unlocked(0.85, 0.85) and not gate_unlocked(0.849, 0.85)


def test_fsrs_spaces_out_correct_answers_and_brings_back_lapses() -> None:
    now = datetime(2026, 1, 5, 8, tzinfo=UTC)
    s1 = review(CardState(), True, now, fuzz=False)
    assert s1.state == "review" and s1.reps == 1
    assert s1.due is not None and s1.due >= now + timedelta(days=1)
    later = s1.due
    s2 = review(s1, True, later, fuzz=False)
    assert s2.due is not None and s2.due - later > s1.due - now  # interval grows
    s3 = review(s2, False, s2.due, fuzz=False)
    assert s3.lapses == 1 and s3.due is not None
    assert s3.due - s2.due <= timedelta(days=2) < s2.due - later  # back soon


def test_interleave_mixes_topics() -> None:
    cards = [("a", 1), ("a", 2), ("a", 3), ("b", 1), ("c", 1), ("b", 2)]
    assert interleave(cards, lambda c: c[0]) == [
        ("a", 1),
        ("b", 1),
        ("c", 1),
        ("a", 2),
        ("b", 2),
        ("a", 3),
    ]
