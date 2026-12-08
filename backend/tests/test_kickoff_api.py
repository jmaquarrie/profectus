import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.fake import FakeProvider
from app.llm.types import LLMError
from app.models import ChangelogEntry, Course


def turn(reply: str, **updates: object) -> str:
    return json.dumps({"reply": reply, "updates": updates})


def start(client: TestClient) -> str:
    r = client.post("/api/courses")
    assert r.status_code == 201
    return str(r.json()["id"])


def test_requires_login(app_client: TestClient) -> None:
    assert app_client.post("/api/courses").status_code == 401
    assert app_client.get("/api/courses").status_code == 401


def test_start_course(learner: TestClient) -> None:
    r = learner.post("/api/courses")
    body = r.json()
    assert body["stage"] == "kickoff" and body["status"] == "kickoff"
    assert body["kickoff"]["transcript"][0]["role"] == "assistant"
    assert body["kickoff"]["step"] == "goal"
    assert [c["id"] for c in learner.get("/api/courses").json()] == [body["id"]]


def test_full_kickoff_conversation(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = start(learner)
    fake_llm.queue(
        turn(
            "Lovely. How much time can you give it?",
            title="Course A",
            goal="Goal A",
            definition_of_done="Done A",
            skill_type="conceptual",
        ),
        turn(
            "Got it. How do you like to be kept on track?",
            availability={"days_per_week": 4, "minutes_per_session": 30, "commute_audio": True},
        ),
        turn(
            "All set. Press 'Find my curriculum' when you're happy.",
            motivation={"style": "streaks"},
            formats=["audio", "reading"],
            data_permissions=[],
            data_permissions_confirmed=True,
        ),
    )

    r = learner.post(f"/api/courses/{cid}/kickoff/messages", json={"content": "I want to learn A"})
    assert r.status_code == 200
    k = r.json()["kickoff"]
    assert k["step"] == "time"
    assert k["transcript"][-2] == {"role": "user", "content": "I want to learn A"}
    assert k["transcript"][-1]["content"].startswith("Lovely")

    # Completing early is refused.
    assert learner.post(f"/api/courses/{cid}/kickoff/complete").status_code == 409

    learner.post(f"/api/courses/{cid}/kickoff/messages", json={"content": "4 x 30 min"})
    r = learner.post(f"/api/courses/{cid}/kickoff/messages", json={"content": "Streaks; audio"})
    assert r.json()["kickoff"]["missing"] == []
    assert r.json()["kickoff"]["step"] == "done"

    # The prompt saw the conversation and what was captured so far.
    last_prompt = fake_llm.calls[-1].messages[-1].content
    assert "Learner: Streaks; audio" in last_prompt and '"goal":"Goal A"' in last_prompt
    assert fake_llm.calls[-1].model == "claude-sonnet-5-5"  # kickoff is a mid-tier prompt

    r = learner.post(f"/api/courses/{cid}/kickoff/complete")
    body = r.json()
    assert body["stage"] == "discovery"
    assert (body["title"], body["goal"], body["skill_type"]) == ("Course A", "Goal A", "conceptual")
    assert body["settings"]["availability"]["days_per_week"] == 4
    assert body["settings"]["data_permissions"] == []

    # Versioned with a reason and visible in the changelog.
    course = db.get(Course, body["id"])
    assert course is not None and course.version == 2
    reasons = db.scalars(select(ChangelogEntry.reason)).all()
    assert "Captured at course kickoff" in reasons

    # The conversation is closed now.
    r = learner.post(f"/api/courses/{cid}/kickoff/messages", json={"content": "more"})
    assert r.status_code == 409


def test_llm_failure_changes_nothing(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = start(learner)
    fake_llm.queue(LLMError("connection refused"))
    r = learner.post(f"/api/courses/{cid}/kickoff/messages", json={"content": "hello"})
    assert r.status_code == 502
    assert "nothing was changed" in r.json()["detail"]
    assert len(learner.get(f"/api/courses/{cid}").json()["kickoff"]["transcript"]) == 1


def test_invalid_llm_output_is_502(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = start(learner)
    fake_llm.queue("not json", '{"updates": {}}')  # original + one repair attempt
    r = learner.post(f"/api/courses/{cid}/kickoff/messages", json={"content": "hello"})
    assert r.status_code == 502


def test_other_users_course_is_404(learner: TestClient, db: Session) -> None:
    from app.auth.service import upsert_user
    from app.services.kickoff import start_course

    other = upsert_user(db, email="other@example.org", name="Other", password="another password")
    course, _ = start_course(db, other)
    assert learner.get(f"/api/courses/{course.id}").status_code == 404
