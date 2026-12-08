"""What the course kickoff conversation captures, and how turns update it.

The LLM proposes updates each turn; code merges and validates them and decides
what is still missing. Nothing here knows about any subject.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import SkillType

Format = Literal["audio", "reading", "video", "hands_on"]

OPENING_MESSAGE = (
    "Hello! Let's set up your new course. What would you like to learn, and why? "
    "Tell me what being 'done' would look like for you."
)


class Availability(BaseModel):
    days_per_week: int | None = Field(default=None, ge=1, le=7)
    minutes_per_session: int | None = Field(default=None, ge=5, le=240)
    best_time: str | None = None
    commute_audio: bool | None = None
    busyness: str | None = None


class Motivation(BaseModel):
    style: Literal["streaks", "gentle_nudges"] | None = None
    calendar_blocks: bool | None = None
    journal_frequency: Literal["daily", "weekly", "fortnightly", "never"] | None = None
    public_log: bool | None = None


class KickoffCapture(BaseModel):
    title: str | None = Field(default=None, max_length=120, description="Short course title")
    goal: str | None = None
    why: str | None = None
    definition_of_done: str | None = None
    skill_type: SkillType | None = None
    availability: Availability = Field(default_factory=Availability)
    motivation: Motivation = Field(default_factory=Motivation)
    formats: list[Format] = Field(default_factory=list)
    data_permissions: list[str] = Field(
        default_factory=list, description="Personal data the course may use; empty means none"
    )
    data_permissions_confirmed: bool = Field(
        default=False, description="True only once the learner has explicitly answered"
    )


class KickoffTurn(BaseModel):
    """What the LLM returns each turn: its reply plus only the fields it learned."""

    reply: str
    updates: KickoffCapture = Field(default_factory=KickoffCapture)


# (field path, step) in the order the conversation covers them.
REQUIRED: tuple[tuple[str, str], ...] = (
    ("goal", "goal"),
    ("definition_of_done", "goal"),
    ("skill_type", "goal"),
    ("availability.days_per_week", "time"),
    ("availability.minutes_per_session", "time"),
    ("motivation.style", "motivation"),
    ("formats", "motivation"),
    ("data_permissions_confirmed", "motivation"),
)
STEPS = ("goal", "time", "motivation")


def _deep_merge(base: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        elif value is not None:
            out[key] = value
    return out


def merge_capture(current: KickoffCapture, updates: KickoffCapture) -> KickoffCapture:
    """Apply only the fields the turn actually set; None never erases a value."""
    delta = updates.model_dump(exclude_unset=True)
    merged = _deep_merge(current.model_dump(), delta)
    # Permissions are only recorded with an explicit answer, never inferred.
    if "data_permissions" in delta and "data_permissions_confirmed" not in delta:
        merged["data_permissions_confirmed"] = current.data_permissions_confirmed
    return KickoffCapture.model_validate(merged)


def _value(capture: KickoffCapture, path: str) -> Any:
    obj: Any = capture
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


def missing_fields(capture: KickoffCapture) -> list[str]:
    missing = []
    for path, _ in REQUIRED:
        v = _value(capture, path)
        if v is None or v is False or v == [] or (isinstance(v, str) and not v.strip()):
            missing.append(path)
    return missing


def current_step(capture: KickoffCapture) -> str:
    """First step with a missing field, or 'done'."""
    missing = set(missing_fields(capture))
    for path, step in REQUIRED:
        if path in missing:
            return step
    return "done"


def course_title(capture: KickoffCapture) -> str:
    if capture.title and capture.title.strip():
        return capture.title.strip()
    goal = (capture.goal or "New course").strip()
    return goal if len(goal) <= 80 else goal[:77].rstrip() + "…"
