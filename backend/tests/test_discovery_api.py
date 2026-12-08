import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.fake import FakeProvider
from app.models import ChangelogEntry, CurriculumSource
from tests.flow import complete_kickoff, discovery_reply


def test_discovery_builds_topic_map(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = complete_kickoff(learner, fake_llm)
    fake_llm.queue(discovery_reply())

    r = learner.post(f"/api/courses/{cid}/discovery")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage"] == "diagnostic"
    tm = body["topic_map"]
    titles = [t["title"] for t in tm["topics"]]
    assert titles[0] == "Topic 1"  # first in every source
    first = tm["topics"][0]
    assert first["agreement"] == 1.0 and first["weight"] == 1.0
    assert len(first["sources"]) == 3

    # Sources are stored with their reason for being chosen; bad URLs dropped.
    rows = db.scalars(select(CurriculumSource)).all()
    assert len(rows) == 3 and all(r.why_chosen and r.created_by == "scout" for r in rows)
    assert sorted(s["url"] is None for s in tm["sources"]) == [False, False, True]
    assert tm["sources"][0]["kind"] == "syllabus"  # heaviest first

    # Research used the strong tier and the course's goal.
    call = fake_llm.calls[-1]
    assert call.model == "claude-opus-5-5"
    assert "Goal A" in call.messages[-1].content

    summaries = db.scalars(select(ChangelogEntry.summary)).all()
    assert any(s.startswith("Built a topic map of") for s in summaries)


def test_discovery_needs_finished_kickoff(learner: TestClient) -> None:
    cid = learner.post("/api/courses").json()["id"]
    assert learner.post(f"/api/courses/{cid}/discovery").status_code == 409


def test_discovery_rejects_too_few_sources(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = complete_kickoff(learner, fake_llm)
    one = json.loads(discovery_reply())
    one["sources"] = one["sources"][:1]
    fake_llm.queue(json.dumps(one), json.dumps(one))
    assert learner.post(f"/api/courses/{cid}/discovery").status_code == 502
    assert learner.get(f"/api/courses/{cid}").json()["stage"] == "discovery"
