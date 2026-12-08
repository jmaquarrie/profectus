import json
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.scopes import AgentRole
from app.auth.service import issue_agent_token
from app.domain.milestone_plan import MilestonePlan, check_plan, next_level, overall_level
from app.llm.fake import FakeProvider
from app.models import (
    ChangelogEntry,
    CourseClass,
    GateExam,
    Milestone,
    Objective,
    StagingDraft,
    Topic,
    WeeklyTarget,
)
from app.models.enums import DraftStatus, DreyfusLevel
from tests.flow import plan_reply, through_diagnostic, topic_keys

# --- domain -----------------------------------------------------------------------

TOPIC_MAP = [{"key": f"k{i}", "title": f"Map topic {i}", "weight": 1 - i / 20} for i in range(12)]


def plan(n: int = 30, **kw: object) -> MilestonePlan:
    return MilestonePlan.model_validate(
        json.loads(plan_reply(n, [t["key"] for t in TOPIC_MAP], **kw))
    )  # type: ignore[arg-type]


def test_valid_plan_passes() -> None:
    check = check_plan(plan(), TOPIC_MAP, min_topics=20, max_topics=40)
    assert check.ok and check.warnings == []


def test_too_few_topics_and_shallow_objectives_fail() -> None:
    check = check_plan(plan(5, bloom="remember"), TOPIC_MAP, min_topics=20, max_topics=40)
    assert any("5 topics" in e for e in check.errors)
    assert any("beyond remember" in e for e in check.errors)


def test_duplicates_fail_and_missed_topics_warn() -> None:
    p = plan()
    p.topics[1].title = "planned topics 1"  # normalises to the same as "Planned topic 1"
    p.topics[3].source_topic_keys = ["nope"]
    check = check_plan(p, TOPIC_MAP, min_topics=20, max_topics=40)
    assert any("duplicate" in e for e in check.errors)
    assert any("unknown topic-map keys: nope" in w for w in check.warnings)
    assert any("Map topic 3" in w for w in check.warnings)  # k3 no longer covered


def test_overall_level_is_weighted_and_capped() -> None:
    w = {"a": 1.0, "b": 0.1}
    assert overall_level({}, w) is DreyfusLevel.novice
    assert (
        overall_level({"a": {"level": "intermediate"}, "b": {"level": "novice"}}, w)
        is DreyfusLevel.beginner
    )
    assert (
        overall_level({"a": {"level": "beginner"}, "b": {"level": "intermediate"}}, w)
        is DreyfusLevel.beginner
    )
    assert overall_level({"a": {"level": "intermediate"}}, w) is DreyfusLevel.intermediate
    assert next_level(DreyfusLevel.novice) is DreyfusLevel.beginner
    assert next_level(DreyfusLevel.expert) is DreyfusLevel.expert


# --- API --------------------------------------------------------------------------


def test_plan_review_regenerate_accept(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_diagnostic(learner, fake_llm)
    keys = topic_keys(learner, cid)
    fake_llm.queue(plan_reply(30, keys))

    body = learner.post(f"/api/courses/{cid}/plan", json={}).json()
    assert body["stage"] == "review"
    plan = body["plan"]
    assert plan["preview"]["topics"] == 30 and plan["preview"]["classes"] == 60
    assert plan["preview"]["sessions_per_week"] == 4
    assert plan["level_from"] in ("novice", "beginner")
    assert fake_llm.calls[-1].model == "claude-opus-5-5"
    first_draft = plan["draft_id"]

    # Regenerate with feedback: the Architect sees it, the old draft is superseded.
    fake_llm.queue(plan_reply(28, keys))
    body = learner.post(
        f"/api/courses/{cid}/plan", json={"feedback": "More practice early on"}
    ).json()
    assert "More practice early on" in fake_llm.calls[-1].messages[-1].content
    assert body["plan"]["preview"]["topics"] == 28
    assert body["plan"]["reason"].startswith("Revised at the learner's request")
    old = db.get(StagingDraft, first_draft)
    assert old is not None and old.status == DraftStatus.rejected and old.version == 2
    assert (
        learner.post(f"/api/courses/{cid}/plan/accept", json={"draft_id": first_draft}).status_code
        == 409
    )

    # Accept: promoted to live content.
    r = learner.post(f"/api/courses/{cid}/plan/accept", json={"draft_id": body["plan"]["draft_id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage"] == "active" and body["status"] == "active"
    ms = body["milestone"]
    assert ms["order"] == 1 and len(ms["topics"]) == 28 and ms["classes_total"] == 56
    assert ms["capstone_brief"] == "A realistic whole task."
    assert ms["forecast_date"] is not None
    assert ms["topics"][0]["objectives"][1]["bloom_level"] == "apply"
    # 56 classes at 4 a week = 14 weeks, plus a week for the gate.
    first = date.fromisoformat(ms["topics"][0]["classes"][0]["scheduled_for"])
    assert (date.fromisoformat(ms["forecast_date"]) - first).days >= 13 * 7

    assert db.scalar(select(func.count()).select_from(Topic)) == 28
    assert db.scalar(select(func.count()).select_from(Objective)) == 56
    assert db.scalar(select(func.count()).select_from(CourseClass)) == 56
    gate = db.scalars(select(GateExam)).one()
    assert gate.items == [] and gate.created_by == "architect"  # the Examiner sets items later
    target = db.scalars(select(WeeklyTarget)).one()
    assert target.plan["sessions"] == 4
    topic = db.scalars(select(Topic)).first()
    assert topic is not None and topic.created_by == "architect" and topic.reason

    # One readable changelog entry for the whole plan, not one per row.
    summaries = db.scalars(select(ChangelogEntry.summary)).all()
    assert sum(s.startswith("Milestone 1 planned: 28 topics, 56 classes") for s in summaries) == 1
    assert not any(s == "Created Topic" for s in summaries)
    promoted = db.scalars(
        select(StagingDraft).where(StagingDraft.status == DraftStatus.promoted)
    ).one()
    assert promoted.promoted_at is not None


def test_failed_checks_get_one_repair(learner: TestClient, fake_llm: FakeProvider) -> None:
    cid = through_diagnostic(learner, fake_llm)
    keys = topic_keys(learner, cid)
    fake_llm.queue(plan_reply(5, keys), plan_reply(30, keys))
    body = learner.post(f"/api/courses/{cid}/plan", json={}).json()
    assert body["stage"] == "review"
    assert "plan has 5 topics" in fake_llm.calls[-1].messages[-1].content  # problems fed back


def test_plan_failing_twice_is_not_kept(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_diagnostic(learner, fake_llm)
    fake_llm.queue(plan_reply(5), plan_reply(6))
    r = learner.post(f"/api/courses/{cid}/plan", json={})
    assert r.status_code == 502 and "didn't pass its checks" in r.json()["detail"]
    assert learner.get(f"/api/courses/{cid}").json()["stage"] == "plan"
    rejected = db.scalars(
        select(StagingDraft).where(StagingDraft.status == DraftStatus.rejected)
    ).all()
    assert len(rejected) == 2 and all(d.audit_report and d.audit_report["errors"] for d in rejected)


def test_plan_needs_finished_diagnostic(learner: TestClient) -> None:
    cid = learner.post("/api/courses").json()["id"]
    assert learner.post(f"/api/courses/{cid}/plan", json={}).status_code == 409


def test_architect_agent_submits_to_staging(
    learner: TestClient, fake_llm: FakeProvider, db: Session
) -> None:
    cid = through_diagnostic(learner, fake_llm)
    keys = topic_keys(learner, cid)
    _, token = issue_agent_token(db, role=AgentRole.architect)
    h = {"Authorization": f"Bearer {token}"}

    payload = {
        "course_id": cid,
        "plan": json.loads(plan_reply(30, keys)),
        "reason": "Weekly review",
    }
    r = learner.post("/agent/milestone-plan", json=payload, headers=h)
    assert r.status_code == 201 and r.json()["status"] == "approved"
    draft = db.get(StagingDraft, r.json()["draft_id"])
    assert draft is not None and draft.created_by == "architect"
    # Staged, not live: nothing promoted until the learner accepts.
    assert db.scalar(select(func.count()).select_from(Milestone)) == 0
    assert learner.get(f"/api/courses/{cid}").json()["stage"] == "review"

    bad = {**payload, "plan": json.loads(plan_reply(3, keys))}
    r = learner.post("/agent/milestone-plan", json=bad, headers=h)
    assert r.json()["status"] == "rejected" and r.json()["errors"]

    _, coach = issue_agent_token(db, role=AgentRole.coach)
    r = learner.post(
        "/agent/milestone-plan", json=payload, headers={"Authorization": f"Bearer {coach}"}
    )
    assert r.status_code == 403
