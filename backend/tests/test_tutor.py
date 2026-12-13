from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.llm.fake import FakeProvider
from tests.flow import check_reply, material_reply, through_plan


def _prepared_class(client: TestClient, fake: FakeProvider) -> tuple[str, str]:
    cid = through_plan(client, fake)
    cls = client.get(f"/api/courses/{cid}").json()["today"]["next_class"]
    fake.queue(material_reply(), check_reply())
    assert client.post(f"/api/courses/{cid}/classes/{cls['id']}/prepare").status_code == 200
    return cid, cls["id"]


def test_ask_the_tutor(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid, class_id = _prepared_class(learner, fake_llm)
    url = f"/api/courses/{cid}/classes/{class_id}/tutor"
    assert learner.get(url).json()["transcript"] == []

    fake_llm.queue(
        json.dumps({"reply": "Good question. What do you think comes first?", "notes": []})
    )
    body = learner.post(url, json={"mode": "ask", "message": "Why does the total matter?"}).json()
    assert [m["role"] for m in body["transcript"]] == ["user", "assistant"]

    call = fake_llm.calls[-1]
    assert call.model == "claude-opus-5-5"
    system = call.messages[0].content
    assert "A paragraph." in system and "Explain idea 1" in system  # the material and objectives
    assert "Check question" not in system  # never the Examiner's questions
    assert "Why does the total matter?" in call.messages[-1].content

    fake_llm.queue(json.dumps({"reply": "Exactly.", "notes": []}))
    body = learner.post(url, json={"mode": "ask", "message": "Because shares need it?"}).json()
    assert len(body["transcript"]) == 4
    assert learner.post(url, json={"mode": "ask", "message": " "}).status_code == 422


def test_teach_back_opens_in_character_and_logs_notes(
    learner: TestClient, fake_llm: FakeProvider
) -> None:
    cid, class_id = _prepared_class(learner, fake_llm)
    url = f"/api/courses/{cid}/classes/{class_id}/tutor"
    fake_llm.queue(json.dumps({"reply": "Hi! I'm new to this. What's the main idea?", "notes": []}))
    body = learner.post(url, json={"mode": "teach_back"}).json()
    assert body["transcript"][0]["role"] == "assistant"
    assert "Open the session" in fake_llm.calls[-1].messages[-1].content

    fake_llm.queue(
        json.dumps(
            {
                "reply": "So the share doesn't depend on the total?",
                "notes": [
                    {"kind": "misconception", "note": "Thinks shares ignore the total"},
                    {"kind": "strength", "note": "Explains the first step clearly"},
                ],
            }
        )
    )
    body = learner.post(url, json={"mode": "teach_back", "message": "You just add them."}).json()
    assert [n["kind"] for n in body["notes"]] == ["misconception", "strength"]
    notes = learner.get(f"/api/courses/{cid}/tutor-notes").json()
    assert notes[0]["class_title"] == "Class 1.1" and notes[0]["mode"] == "teach_back"
    # Ask mode keeps its own conversation.
    assert learner.get(url, params={"mode": "ask"}).json()["transcript"] == []
    # A new round starts fresh.
    fake_llm.queue(json.dumps({"reply": "Hello again!", "notes": []}))
    fresh = learner.post(url, json={"mode": "teach_back", "new": True}).json()
    assert len(fresh["transcript"]) == 1 and fresh["id"] != body["id"]


def test_failed_tutor_turn_saves_nothing(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid, class_id = _prepared_class(learner, fake_llm)
    url = f"/api/courses/{cid}/classes/{class_id}/tutor"
    r = learner.post(url, json={"mode": "ask", "message": "Hello?"})  # nothing queued: fails
    assert r.status_code == 502
    assert learner.get(url).json()["transcript"] == []


def test_tutor_needs_a_prepared_class(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = through_plan(learner, fake_llm)
    cls = learner.get(f"/api/courses/{cid}").json()["today"]["next_class"]
    r = learner.post(
        f"/api/courses/{cid}/classes/{cls['id']}/tutor", json={"mode": "ask", "message": "Hi"}
    )
    assert r.status_code == 409
