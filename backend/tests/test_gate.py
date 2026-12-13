from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.fake import FakeProvider
from app.models import ChangelogEntry, Course, Milestone
from tests.flow import through_plan

N_TOPICS = 30


def exam_reply(n_topics: int = N_TOPICS, *, skip_topic: int | None = None) -> str:
    items: list[dict[str, object]] = []
    for t in range(1, n_topics + 1):
        if t == skip_topic:
            continue
        items.append(
            {
                "kind": "mcq",
                "objective": 2 * t - 1,
                "prompt": f"Exam question {t}?",
                "options": ["Right", "Wrong", "Also wrong"],
                "correct_index": 0,
                "misconceptions": [None, "Slip", None],
                "explanation": "Because.",
            }
        )
    items.append(
        {
            "kind": "numeric",
            "objective": 2,
            "prompt": "Take {p} and add {q}.",
            "values": {"p": 10, "q": 5},
            "formula": "p + q",
            "decimals": 0,
            "explanation": "Add.",
        }
    )
    crit = [
        {"name": "Accuracy", "descriptor": "Correct throughout", "points": 4},
        {"name": "Reasoning", "descriptor": "Each step justified", "points": 6},
    ]
    return json.dumps(
        {
            "items": items,
            "written": [
                {"objective": 4, "prompt": "Explain idea 2 in your own words.", "criteria": crit}
            ],
            "capstone_rubric": [
                {"name": "Scope", "descriptor": "Covers the brief", "points": 5},
                {"name": "Method", "descriptor": "Sound method", "points": 5},
                {"name": "Communication", "descriptor": "Clear", "points": 5},
            ],
        }
    )


def marks_reply(points: dict[str, float]) -> str:
    return json.dumps(
        {
            "marks": [
                {"criterion": k, "points": v, "comment": "Noted."} for k, v in points.items()
            ],
            "summary": "Feedback.",
        }
    )


def _course(client: TestClient, fake: FakeProvider, db: Session, mastery: float) -> str:
    cid = through_plan(client, fake)
    course = db.get_one(Course, cid)
    milestone = db.get_one(Milestone, course.current_milestone_id)
    milestone.mastery_pct = mastery
    db.commit()
    return cid


def _answers(gate: dict[str, object], wrong: int = 0) -> dict[str, object]:
    exam = gate["exam"]
    assert isinstance(exam, dict)
    out: dict[str, object] = {}
    for it in exam["items"]:
        out[it["id"]] = 15 if it["kind"] == "numeric" else 0
    for k in list(out)[:wrong]:
        out[k] = 1
    return out


def test_gate_locked_below_threshold(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = _course(learner, fake_llm, db, 0.5)
    gate = learner.get(f"/api/courses/{cid}/gate").json()
    assert gate["unlocked"] is False and gate["exam"] is None
    assert gate["capstone_brief"] == "A realistic whole task."
    r = learner.post(f"/api/courses/{cid}/gate/exam")
    assert r.status_code == 409 and "85%" in r.json()["detail"]


def test_exam_set_from_objectives_and_passed_with_capstone(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = _course(learner, fake_llm, db, 0.9)
    fake_llm.queue(exam_reply())
    gate = learner.post(f"/api/courses/{cid}/gate/exam").json()
    call = fake_llm.calls[-1]
    assert call.model == "claude-opus-5-5"
    prompt = "\n".join(m.content for m in call.messages)
    assert "Explain idea 30" in prompt and "A paragraph." not in prompt  # objectives only
    exam = gate["exam"]
    assert exam["status"] == "ready" and len(exam["items"]) == N_TOPICS + 1
    assert "correct_index" not in json.dumps(exam["items"])  # answers never sent before sitting
    # Setting again while unsat returns the same exam without calling Hermes.
    n = len(fake_llm.calls)
    assert learner.post(f"/api/courses/{cid}/gate/exam").json()["exam"]["id"] == exam["id"]
    assert len(fake_llm.calls) == n

    # 30 of 31 right, written 8 of 10 → (30 + 8) / 41 = 0.9268
    fake_llm.queue(marks_reply({"Accuracy": 4, "Reasoning": 4, "Made up": 9}))
    body = learner.post(
        f"/api/courses/{cid}/gate/exam/answers",
        json={"answers": _answers(gate, wrong=1), "written": {"w1": "My explanation."}},
    ).json()
    result = body["exam"]["result"]
    assert result["right"] == 30 and result["total"] == 31
    assert result["written"][0]["points"] == 8 and result["written"][0]["max"] == 10
    assert result["score"] == round(38 / 41, 4) and result["passed"] is True
    assert body["milestone_status"] != "passed"  # the capstone is still to come
    assert "ignore" in fake_llm.calls[-1].messages[0].content.lower()

    # A capstone below the threshold, then a resubmission that passes.
    fake_llm.queue(marks_reply({"Scope": 5, "Method": 2, "Communication": 3}))
    body = learner.post(f"/api/courses/{cid}/gate/capstone", json={"text": "Draft."}).json()
    assert body["capstone"]["score"] == round(10 / 15, 4) and not body["capstone"]["passed"]
    fake_llm.queue(marks_reply({"Scope": 5, "Method": 5, "Communication": 4}))
    body = learner.post(f"/api/courses/{cid}/gate/capstone", json={"text": "Better."}).json()
    assert body["capstone"]["passed"] is True
    assert body["milestone_status"] == "passed"
    summaries = db.scalars(select(ChangelogEntry.summary)).all()
    assert "Milestone 1 passed" in summaries
    assert any(s.startswith("Gate exam set:") for s in summaries)


def test_failed_exam_can_be_retaken(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = _course(learner, fake_llm, db, 0.9)
    fake_llm.queue(exam_reply())
    gate = learner.post(f"/api/courses/{cid}/gate/exam").json()
    body = learner.post(
        f"/api/courses/{cid}/gate/exam/answers",
        json={"answers": _answers(gate, wrong=20), "written": {}},  # blank written: no LLM call
    ).json()
    assert body["exam"]["result"]["passed"] is False
    assert learner.post(f"/api/courses/{cid}/gate/exam/answers", json={}).status_code == 409

    fake_llm.queue(exam_reply())
    retake = learner.post(f"/api/courses/{cid}/gate/exam").json()
    assert retake["exam"]["id"] != gate["exam"]["id"]
    assert retake["exam"]["status"] == "ready" and retake["exam"]["result"] is None


def test_exam_missing_a_topic_is_retried_then_refused(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = _course(learner, fake_llm, db, 0.9)
    fake_llm.queue(exam_reply(skip_topic=7), exam_reply(skip_topic=7))
    r = learner.post(f"/api/courses/{cid}/gate/exam")
    assert r.status_code == 502 and "[7]" in r.json()["detail"]
    assert "[7]" in fake_llm.calls[-1].messages[-1].content  # the problem was fed back
    assert learner.get(f"/api/courses/{cid}/gate").json()["exam"] is None
