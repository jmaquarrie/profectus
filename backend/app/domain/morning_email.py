"""The morning email, composed by code from the learner's data.

Every figure here comes from the database. The Coach (via Hermes) adds only a
short note of encouragement on top, and the email still goes without it if
Hermes is unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class ClassLine:
    title: str
    topic: str
    when: date | None
    prepared: bool


@dataclass
class HomeworkLine:
    title: str
    due_on: date | None


@dataclass
class CourseDigest:
    title: str
    milestone_order: int
    level_from: str
    level_to: str
    mastery_pct: float
    threshold: float
    forecast_date: date | None
    sessions_done: int
    sessions_target: int
    today_class: ClassLine | None
    next_classes: list[ClassLine] = field(default_factory=list)
    reviews_due: int = 0
    homework: list[HomeworkLine] = field(default_factory=list)
    materials: list[tuple[str, str]] = field(default_factory=list)  # (title, url)
    mistakes_open: int = 0


@dataclass
class MorningEmail:
    subject: str
    body: str


LEVEL = {
    "novice": "Novice",
    "beginner": "Beginner",
    "intermediate": "Intermediate",
    "advanced": "Advanced",
    "expert": "Expert",
}


def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def _when(d: date | None, today: date) -> str:
    if d is None:
        return "unscheduled"
    if d < today:
        return f"catch-up from {_day(d)}"
    if d == today:
        return "today"
    if (d - today).days == 1:
        return "tomorrow"
    return _day(d)


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def subject_for(today: date, digests: list[CourseDigest]) -> str:
    lead = next((d.today_class for d in digests if d.today_class), None)
    base = f"Profectus · {_day(today)}"
    return f"{base}: {lead.title}" if lead else f"{base}: your progress"


def compose(
    name: str,
    today: date,
    digests: list[CourseDigest],
    coach_note: str | None = None,
    app_url: str | None = None,
) -> MorningEmail:
    first = name.split()[0] if name.strip() else "there"
    lines = [f"Good morning, {first}.", ""]
    if coach_note:
        lines += [coach_note.strip(), ""]
    for d in digests:
        lines += [d.title.upper(), ""]
        if d.today_class:
            c = d.today_class
            ready = "" if c.prepared else " (it will be prepared when you open it)"
            lines.append(f"Today's class: {c.title} · {c.topic}{ready}")
        else:
            lines.append("No class today: a good day for reviews or homework.")
        if d.reviews_due:
            noun = "question" if d.reviews_due == 1 else "questions"
            lines.append(f"Reviews due: {d.reviews_due} {noun} (a few minutes).")
        lines.append("")

        lines.append("Progress")
        lines.append(
            f"- Milestone {d.milestone_order} ({LEVEL.get(d.level_from, d.level_from)} → "
            f"{LEVEL.get(d.level_to, d.level_to)}): {_pct(d.mastery_pct)} mastery; "
            f"the gate exam unlocks at {_pct(d.threshold)}."
        )
        if d.sessions_target:
            lines.append(f"- This week: {d.sessions_done} of {d.sessions_target} sessions done.")
        if d.forecast_date:
            lines.append(f"- Gate forecast at your current pace: {_day(d.forecast_date)}.")
        if d.mistakes_open:
            lines.append(f"- Open items in your mistakes journal: {d.mistakes_open}.")
        lines.append("")

        if d.next_classes:
            lines.append("Coming up")
            lines += [f"- {_when(c.when, today)}: {c.title} · {c.topic}" for c in d.next_classes]
            lines.append("")
        if d.homework:
            lines.append("Homework")
            lines += [
                f"- {h.title} (due {_when(h.due_on, today)})"
                + (" — overdue" if h.due_on and h.due_on < today else "")
                for h in d.homework
            ]
            lines.append("")
        if d.materials:
            lines.append("Extra materials")
            lines += [f"- {t}: {u}" for t, u in d.materials]
            lines.append("")
    if app_url:
        lines += [f"Open Profectus: {app_url.rstrip('/')}/", ""]
    lines.append("You get this email every morning while a course is active.")
    return MorningEmail(subject=subject_for(today, digests), body="\n".join(lines).strip() + "\n")


def coach_facts(today: date, digests: list[CourseDigest]) -> list[str]:
    """Plain facts for the Coach's note. No personal data beyond study progress."""
    facts = []
    for d in digests:
        facts.append(
            f"{d.title}: {_pct(d.mastery_pct)} mastery of milestone {d.milestone_order}; "
            f"{d.sessions_done}/{d.sessions_target} sessions this week; "
            f"{d.reviews_due} reviews due; {len(d.homework)} homework open; "
            f"{d.mistakes_open} open mistakes"
            + (f"; today's class: {d.today_class.title}" if d.today_class else "; no class today")
        )
    facts.append(f"Today is {today:%A}.")
    return facts
