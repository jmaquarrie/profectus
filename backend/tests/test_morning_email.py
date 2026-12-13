from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.morning_email import ClassLine, CourseDigest, HomeworkLine, compose
from app.llm.client import ListRecorder, LLMClient
from app.llm.fake import FakeProvider
from app.models import OutboundEmail
from app.services.morning_email import send_morning_emails
from tests.flow import through_plan

TODAY = date(2027, 3, 3)  # a Wednesday


def _digest(**kw: object) -> CourseDigest:
    base: dict[str, object] = {
        "title": "Course A",
        "milestone_order": 1,
        "level_from": "novice",
        "level_to": "beginner",
        "mastery_pct": 0.426,
        "threshold": 0.85,
        "forecast_date": date(2027, 5, 17),
        "sessions_done": 1,
        "sessions_target": 3,
        "today_class": ClassLine("Class one", "Topic one", TODAY, True),
        "next_classes": [
            ClassLine("Class two", "Topic one", TODAY + timedelta(days=1), False),
            ClassLine("Class zero", "Topic zero", TODAY - timedelta(days=2), True),
        ],
        "reviews_due": 4,
        "homework": [
            HomeworkLine("Late task", TODAY - timedelta(days=1)),
            HomeworkLine("Next task", TODAY + timedelta(days=2)),
        ],
        "materials": [("Source one", "https://example.org/one")],
        "mistakes_open": 2,
    }
    base.update(kw)
    return CourseDigest(**base)  # type: ignore[arg-type]


def test_compose_lists_figures_computed_by_code() -> None:
    email = compose("Sam Learner", TODAY, [_digest()], "Keep going.", "https://p.example.org/")
    assert email.subject == "Profectus · Wed 3 Mar: Class one"
    body = email.body
    for line in [
        "Good morning, Sam.",
        "Keep going.",
        "Today's class: Class one · Topic one",
        "Reviews due: 4 questions",
        "Milestone 1 (Novice → Beginner): 43% mastery; the gate exam unlocks at 85%.",
        "This week: 1 of 3 sessions done.",
        "Gate forecast at your current pace: Mon 17 May.",
        "Open items in your mistakes journal: 2.",
        "- tomorrow: Class two · Topic one",
        "- catch-up from Mon 1 Mar: Class zero · Topic zero",
        "- Late task (due catch-up from Tue 2 Mar) — overdue",
        "- Source one: https://example.org/one",
        "Open Profectus: https://p.example.org/",
    ]:
        assert line in body, line


def test_compose_without_class_or_note() -> None:
    email = compose("", TODAY, [_digest(today_class=None, reviews_due=0)])
    assert email.subject.endswith(": your progress")
    assert "No class today" in email.body and "Reviews due" not in email.body
    assert email.body.startswith("Good morning, there.")


def test_send_once_a_day_with_coach_note(
    learner: TestClient, fake_llm: FakeProvider, db: Session, settings: Settings
) -> None:
    through_plan(learner, fake_llm)
    cfg = settings.model_copy(
        update={"smtp_host": "smtp.example.org", "email_from": "p@example.org"}
    )
    llm = LLMClient(fake_llm, cfg, ListRecorder())
    sent: list[tuple[str, str]] = []

    def sender(_: Settings, to: str, email: object) -> None:
        sent.append((to, email.body))  # type: ignore[attr-defined]

    fake_llm.queue("A steady start: one class today and a short review.")
    out = send_morning_emails(db, cfg, llm, sender=sender)
    assert [o.status for o in out] == ["sent"]
    assert sent[0][0] == "learner@example.org"
    assert sent[0][1].splitlines()[2] == "A steady start: one class today and a short review."
    coach = fake_llm.calls[-1]
    assert coach.model == "claude-haiku-5-5"
    assert "learner@example.org" not in coach.messages[-1].content  # no personal data
    row = db.scalars(select(OutboundEmail)).one()
    assert row.status == "sent" and row.created_by == "coach"

    # Second run the same day: skipped.
    assert [o.status for o in send_morning_emails(db, cfg, llm, sender=sender)] == ["skipped"]
    assert len(sent) == 1


def test_email_goes_without_coach_when_hermes_fails_and_records_smtp_errors(
    learner: TestClient, fake_llm: FakeProvider, db: Session, settings: Settings
) -> None:
    through_plan(learner, fake_llm)
    cfg = settings.model_copy(
        update={"smtp_host": "smtp.example.org", "email_from": "p@example.org"}
    )
    llm = LLMClient(fake_llm, cfg, ListRecorder())  # nothing queued: the fake raises

    def broken(*_: object) -> None:
        raise ConnectionRefusedError("no SMTP")

    out = send_morning_emails(db, cfg, llm, sender=broken)
    assert out[0].status == "failed" and "no SMTP" in (out[0].error or "")
    assert out[0].body.startswith("Good morning, Learner.\n\nCOURSE")
    # A failed send is retried on the next run.
    assert send_morning_emails(db, cfg, None, sender=lambda *_: None)[0].status == "sent"


def test_without_smtp_it_is_a_dry_run(
    learner: TestClient, fake_llm: FakeProvider, db: Session, settings: Settings
) -> None:
    through_plan(learner, fake_llm)
    out = send_morning_emails(db, settings, None)
    assert out[0].status == "dry_run" and "COURSE A" in out[0].body
    assert db.scalars(select(OutboundEmail)).first() is None
