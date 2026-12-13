from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.llm.fake import FakeProvider
from app.models import ChangelogEntry, Homework, Item, Mistake, Objective, ReviewCard, StagingDraft
from app.models.enums import DraftKind, DraftStatus
from tests.flow import check_reply, material_reply, through_plan


def _first_class(client: TestClient, cid: str) -> dict[str, Any]:
    today = client.get(f"/api/courses/{cid}").json()["today"]
    assert today["next_class"] is not None
    return today["next_class"]


def _prepare(client: TestClient, fake: FakeProvider, cid: str) -> dict[str, Any]:
    cls = _first_class(client, cid)
    fake.queue(material_reply(), check_reply())
    r = client.post(f"/api/courses/{cid}/classes/{cls['id']}/prepare")
    assert r.status_code == 200, r.text
    return r.json()


def test_today_lists_the_next_class_unprepared(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = through_plan(learner, fake_llm)
    today = learner.get(f"/api/courses/{cid}").json()["today"]
    assert today["next_class"]["prepared"] is False
    assert today["reviews_due"] == 0 and today["homework"] == []
    assert today["week"] == {"sessions_done": 0, "sessions_target": 4, "minutes_per_session": 30}
    cls = learner.get(f"/api/courses/{cid}/classes/{today['next_class']['id']}").json()
    assert cls["content"] is None and cls["class_count"] == 2


def test_prepare_class_author_then_examiner_staged_and_promoted(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_plan(learner, fake_llm)
    cls = _prepare(learner, fake_llm, cid)

    # The Author got the objectives and sources; the Examiner never saw the material.
    author, examiner = fake_llm.calls[-2], fake_llm.calls[-1]
    assert "Explain idea 1" in author.messages[-1].content
    assert "Curriculum sources" in author.messages[-1].content
    assert "Explain idea 1" in examiner.messages[-1].content
    assert "The idea" not in examiner.messages[-1].content
    assert "A paragraph" not in " ".join(m.content for m in examiner.messages)
    assert author.model == "claude-opus-5-5"

    assert cls["status"] == "live" and cls["prepared"]
    content = cls["content"]
    assert [s["heading"] for s in content["sections"]] == ["The idea", "Why it matters"]
    # Numbers computed by code, not the LLM.
    we = content["worked_example"]
    assert we["scenario"] == "You have 120 of one thing and 30 of another."
    assert [s["display"] for s in we["steps"]] == ["150", "80.0%"]
    check = content["check"]
    assert len(check) == 4 and all(i["result"] is None for i in check)
    assert all("correct_index" not in i and "answer" not in i for i in check)
    assert check[3]["prompt"] == "Take 1,000 and add 234.50."
    assert content["warm_up"] == []

    draft = db.scalars(
        select(StagingDraft).where(StagingDraft.kind == DraftKind.class_version)
    ).one()
    assert draft.status == DraftStatus.promoted
    creators = dict(
        db.execute(select(Item.created_by, func.count()).group_by(Item.created_by)).all()
    )
    assert creators == {"author": 2, "examiner": 4}
    entry = db.scalars(
        select(ChangelogEntry).where(ChangelogEntry.summary.like("Prepared class%"))
    ).one()
    assert entry.created_by == "author"

    # Preparing again is a no-op (no more LLM calls).
    n = len(fake_llm.calls)
    learner.post(f"/api/courses/{cid}/classes/{cls['id']}/prepare")
    assert len(fake_llm.calls) == n


def test_bad_content_is_retried_then_rejected_without_promotion(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_plan(learner, fake_llm)
    cls = _first_class(learner, cid)
    uncited = json.loads(material_reply())
    uncited["sections"][0]["sources"] = []
    fake_llm.queue(json.dumps(uncited), json.dumps(uncited), check_reply(), check_reply())
    r = learner.post(f"/api/courses/{cid}/classes/{cls['id']}/prepare")
    assert r.status_code == 502 and "cites no source" in r.json()["detail"]
    # The retry told the Author what was wrong.
    assert [c.messages[-1].content.count("cites no source") for c in fake_llm.calls[-3:]] == [
        0,
        1,
        0,
    ]
    assert db.scalar(select(func.count(Item.id))) == 0
    draft = db.scalars(
        select(StagingDraft).where(StagingDraft.kind == DraftKind.class_version)
    ).one()
    assert draft.status == DraftStatus.rejected
    assert learner.get(f"/api/courses/{cid}/classes/{cls['id']}").json()["content"] is None


def test_answers_marked_by_code_with_mistakes_reviews_and_mastery(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_plan(learner, fake_llm)
    cls = _prepare(learner, fake_llm, cid)
    check = cls["content"]["check"]

    def answer(item: dict[str, Any], response: Any, source: str = "check") -> dict[str, Any]:
        r = learner.post(
            f"/api/courses/{cid}/items/{item['id']}/answer",
            json={"response": response, "source": source, "class_id": cls["id"]},
        )
        assert r.status_code == 200, r.text
        return r.json()

    right = answer(check[0], 0)
    assert right["correct"] and right["correct_index"] == 0
    wrong = answer(check[1], 1)
    assert not wrong["correct"] and wrong["misconception"] == "Misconception 2"
    dont_know = answer(check[2], None)
    assert dont_know["dont_know"] and not dont_know["correct"]
    numeric = answer(check[3], "1,234.5")
    assert numeric["correct"] and numeric["display"] == "1,234.5"
    # Answers are final: a second answer returns the first result.
    assert answer(check[1], 0)["correct"] is False

    mistakes = learner.get(f"/api/courses/{cid}/mistakes").json()
    assert [m["misconception"] for m in mistakes] == ["Misconception 2"]
    assert mistakes[0]["your_answer"] == 1 and mistakes[0]["resolved_at"] is None
    assert db.scalar(select(func.count(ReviewCard.id))) == 4

    # Mastery: Examiner items only, recency-weighted with an evidence factor.
    objectives = db.scalars(select(Objective).order_by(Objective.mastery_pct.desc())).all()
    assert objectives[0].mastery_pct > 0
    ms = learner.get(f"/api/courses/{cid}").json()["milestone"]
    assert 0 < ms["mastery_pct"] < 0.1
    assert ms["topics"][0]["mastery_pct"] > 0

    # Practice items (Author) don't move mastery.
    before = ms["mastery_pct"]
    practice_item = cls["content"]["activity"]["items"][1]
    assert answer(practice_item, 48, "activity")["correct"]
    assert learner.get(f"/api/courses/{cid}").json()["milestone"]["mastery_pct"] == before

    # Reload: answered questions come back with their results.
    again = learner.get(f"/api/courses/{cid}/classes/{cls['id']}").json()
    assert [i["result"]["correct"] for i in again["content"]["check"]] == [True, False, False, True]


def test_complete_class_logs_session_and_homework(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_plan(learner, fake_llm)
    cls = _prepare(learner, fake_llm, cid)
    r = learner.post(f"/api/courses/{cid}/classes/{cls['id']}/complete")
    assert r.status_code == 200 and r.json()["status"] == "completed"
    learner.post(f"/api/courses/{cid}/classes/{cls['id']}/complete")  # idempotent
    today = learner.get(f"/api/courses/{cid}").json()["today"]
    assert today["week"]["sessions_done"] == 1
    assert today["next_class"]["id"] != cls["id"]
    assert [h["title"] for h in today["homework"]] == ["Apply it"]
    hw = db.scalars(select(Homework)).one()
    r = learner.patch(f"/api/courses/{cid}/homework/{hw.id}", json={"status": "submitted"})
    assert r.json()["status"] == "submitted"
    assert learner.get(f"/api/courses/{cid}").json()["today"]["homework"] == []
    lib = learner.get(f"/api/courses/{cid}/library").json()
    assert lib["curriculum"] and lib["cited"][0]["url"] == "https://example.org/one"
    assert lib["homework"][0]["status"] == "submitted"


def test_unprepared_class_cannot_be_completed(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = through_plan(learner, fake_llm)
    cls = _first_class(learner, cid)
    assert learner.post(f"/api/courses/{cid}/classes/{cls['id']}/complete").status_code == 409


def test_reviews_and_warm_up_bring_back_earlier_questions(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_plan(learner, fake_llm)
    cls = _prepare(learner, fake_llm, cid)
    first = cls["content"]["check"][1]
    learner.post(
        f"/api/courses/{cid}/items/{first['id']}/answer",
        json={"response": 2, "source": "check", "class_id": cls["id"]},
    )
    learner.post(f"/api/courses/{cid}/classes/{cls['id']}/complete")
    # Make the card due now.
    card = db.scalars(select(ReviewCard)).one()
    db.execute(ReviewCard.__table__.update().where(ReviewCard.id == card.id).values(due=func.now()))
    db.commit()

    reviews = learner.get(f"/api/courses/{cid}/reviews").json()
    assert reviews["due"] == 1 and reviews["items"][0]["id"] == first["id"]
    assert learner.get(f"/api/courses/{cid}").json()["today"]["reviews_due"] == 1

    # The next class's warm-up picks it up too.
    nxt = _prepare(learner, fake_llm, cid)
    assert [i["id"] for i in nxt["content"]["warm_up"]] == [first["id"]]

    # Getting it right in review resolves the mistake and schedules it further out.
    r = learner.post(
        f"/api/courses/{cid}/items/{first['id']}/answer", json={"response": 0, "source": "review"}
    ).json()
    assert r["correct"]
    assert db.scalars(select(Mistake)).one().resolved_at is not None
    assert learner.get(f"/api/courses/{cid}/reviews").json()["due"] == 0


def test_journal_entries(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = through_plan(learner, fake_llm)
    r = learner.post(
        f"/api/courses/{cid}/journal", json={"prompt": "How's it going?", "body": "Well."}
    )
    assert r.status_code == 201
    assert [e["body"] for e in learner.get(f"/api/courses/{cid}/journal").json()] == ["Well."]


def test_prepare_upcoming_fills_the_window(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    from app.config import Settings
    from app.llm.client import ListRecorder, LLMClient
    from app.services.class_prep import prepare_upcoming

    cid = through_plan(learner, fake_llm)
    settings: Settings = learner.app.state.settings  # type: ignore[attr-defined]
    llm = LLMClient(fake_llm, settings, ListRecorder())
    fake_llm.queue(*[r for _ in range(3) for r in (material_reply(), check_reply())])
    out = prepare_upcoming(db, llm, settings, window=3)
    assert len(out["prepared"]) == 3 and out["failed"] == []
    ms = learner.get(f"/api/courses/{cid}").json()["milestone"]
    prepared = [c for t in ms["topics"] for c in t["classes"] if c["prepared"]]
    assert len(prepared) == 3
    # Running again does nothing new.
    assert prepare_upcoming(db, llm, settings, window=3)["prepared"] == []


def test_missed_classes_move_along_with_a_changelog_entry(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    from datetime import timedelta

    from app.models import CourseClass, Milestone

    cid = through_plan(learner, fake_llm)
    before = learner.get(f"/api/courses/{cid}").json()
    first_id = before["today"]["next_class"]["id"]
    old_gate = before["milestone"]["forecast_date"]
    # Pretend the plan started a fortnight ago and nothing was done.
    db.execute(
        CourseClass.__table__.update().values(
            scheduled_for=CourseClass.scheduled_for - timedelta(days=14)
        )
    )
    db.commit()

    after = learner.get(f"/api/courses/{cid}").json()
    nxt = after["today"]["next_class"]
    assert nxt["id"] == first_id  # same teaching order
    from app.models import User
    from app.services.practice import user_today

    today = user_today(db.scalars(select(User)).one())
    assert nxt["scheduled_for"] >= today.isoformat()
    assert all(c["scheduled_for"] >= today.isoformat() for c in after["today"]["upcoming"])
    assert after["milestone"]["forecast_date"] >= old_gate
    entry = db.scalars(select(ChangelogEntry).where(ChangelogEntry.summary.like("Moved %"))).one()
    assert "weren't done yet" in entry.reason and entry.created_by == "system"
    ms = db.scalars(select(Milestone)).one()
    assert ms.version >= 2
    # Loading again changes nothing more.
    learner.get(f"/api/courses/{cid}")
    assert (
        db.scalar(
            select(func.count(ChangelogEntry.id)).where(ChangelogEntry.summary.like("Moved %"))
        )
        == 1
    )
