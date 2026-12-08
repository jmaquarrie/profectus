import json
import random

import pytest
from fastapi.testclient import TestClient

from app.domain.diagnostic import (
    DiagnosticDraft,
    coverage,
    level_for,
    prepare_items,
    public_items,
    score,
    select_topics,
)
from app.llm.fake import FakeProvider
from app.models.enums import DreyfusLevel
from tests.flow import diagnostic_reply, through_discovery

# --- domain -----------------------------------------------------------------------


def test_select_topics_heaviest_in_teaching_order() -> None:
    topics = [{"key": k, "weight": w} for k, w in [("a", 0.2), ("b", 1.0), ("c", 0.5), ("d", 0.9)]]
    assert [t["key"] for t in select_topics(topics, 2)] == ["b", "d"]
    assert [t["key"] for t in select_topics(topics, 3)] == ["b", "c", "d"]


@pytest.mark.parametrize(
    ("basic", "advanced", "level"),
    [
        (True, True, DreyfusLevel.intermediate),
        (True, False, DreyfusLevel.beginner),
        (False, True, DreyfusLevel.novice),  # lucky guess
        (False, False, DreyfusLevel.novice),
        (None, True, DreyfusLevel.beginner),
        (True, None, DreyfusLevel.beginner),
        (None, False, DreyfusLevel.novice),
    ],
)
def test_level_for(basic: bool | None, advanced: bool | None, level: DreyfusLevel) -> None:
    assert level_for(basic, advanced) is level


def draft(*items: dict[str, object]) -> DiagnosticDraft:
    return DiagnosticDraft.model_validate({"items": list(items)})


def item(topic: str, difficulty: str = "basic", **kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "topic_key": topic,
        "difficulty": difficulty,
        "prompt": "Q?",
        "options": ["Right", "W1", "W2", "W3"],
        "correct_index": 0,
    }
    return {**base, **kw}


def test_prepare_items_validates_shuffles_and_orders() -> None:
    d = draft(
        item("b", "advanced"),
        item("a"),
        item("a"),  # duplicate slot: dropped
        item("zzz"),  # unknown topic: dropped
        item("b", options=["X", "x", "Y", "Z"]),  # duplicate options: dropped
        item("a", "advanced", correct_index=7),  # out of range: dropped
    )
    items = prepare_items(d, ["a", "b"], random.Random(1))
    assert [(it["topic_key"], it["difficulty"]) for it in items] == [
        ("a", "basic"),
        ("b", "advanced"),
    ]
    for it in items:
        assert it["options"][it["correct_index"]] == "Right"  # remapped after shuffling
    assert coverage(items, {"a", "b", "c"}) == pytest.approx(2 / 3)


def test_shuffling_moves_the_answer() -> None:
    d = draft(*[item(f"t{i}") for i in range(20)])
    items = prepare_items(d, [f"t{i}" for i in range(20)], random.Random(7))
    assert len({it["correct_index"] for it in items}) > 1


def test_public_items_hide_the_key() -> None:
    items = prepare_items(draft(item("a")), ["a"])
    assert set(public_items(items)[0]) == {"id", "topic_key", "prompt", "options"}


def test_score() -> None:
    items = [
        {"id": "1", "topic_key": "a", "difficulty": "basic", "correct_index": 2},
        {"id": "2", "topic_key": "a", "difficulty": "advanced", "correct_index": 0},
        {"id": "3", "topic_key": "b", "difficulty": "basic", "correct_index": 1},
        {"id": "4", "topic_key": "b", "difficulty": "advanced", "correct_index": 1},
    ]
    results = score(items, {"1": 2, "2": 3, "3": None, "4": 1})
    assert results["a"] == {"level": "beginner", "score": 0.333, "correct": 1, "total": 2}
    assert results["b"] == {"level": "novice", "score": 0.667, "correct": 1, "total": 2}


# --- API --------------------------------------------------------------------------


def test_diagnostic_flow(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid, keys = through_discovery(learner, fake_llm)
    fake_llm.queue(diagnostic_reply(keys))

    body = learner.post(f"/api/courses/{cid}/diagnostic").json()
    diag = body["diagnostic"]
    assert diag["status"] == "in_progress" and body["stage"] == "diagnostic"
    assert len(diag["items"]) == 2 * 12  # 12 topics tested by default, 2 items each
    assert all("correct_index" not in it for it in diag["items"])  # key stays server-side
    assert fake_llm.calls[-1].model == "claude-sonnet-5-5"

    # Asking again returns the same test without another LLM call.
    calls = len(fake_llm.calls)
    again = learner.post(f"/api/courses/{cid}/diagnostic").json()["diagnostic"]
    assert again["id"] == diag["id"] and len(fake_llm.calls) == calls

    # Every question must be answered (null = "I don't know").
    first = diag["items"][0]
    partial = {first["id"]: 0}
    r = learner.post(f"/api/courses/{cid}/diagnostic/answers", json={"answers": partial})
    assert r.status_code == 422

    answers = {it["id"]: it["options"].index("Right") for it in diag["items"]}
    answers[first["id"]] = None
    r = learner.post(f"/api/courses/{cid}/diagnostic/answers", json={"answers": answers})
    body = r.json()
    assert body["stage"] == "plan"
    results = {res["topic_key"]: res for res in body["diagnostic"]["results"]}
    assert results[first["topic_key"]]["level"] == "novice"  # basic unknown, advanced right
    assert sum(r["level"] == "intermediate" for r in results.values()) == 11
    assert "correct_index" in body["diagnostic"]["items"][0]  # revealed afterwards


def test_diagnostic_with_poor_coverage_is_rejected(
    learner: TestClient, fake_llm: FakeProvider
) -> None:
    cid, keys = through_discovery(learner, fake_llm)
    bad = json.loads(diagnostic_reply(keys[:2]))
    fake_llm.queue(json.dumps(bad))
    assert learner.post(f"/api/courses/{cid}/diagnostic").status_code == 502
    assert learner.get(f"/api/courses/{cid}").json().get("diagnostic") is None
