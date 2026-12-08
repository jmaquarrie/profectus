from app.domain.kickoff import (
    KickoffCapture,
    course_title,
    current_step,
    merge_capture,
    missing_fields,
)
from app.models.enums import SkillType

FULL = {
    "goal": "Learn the subject well enough to use it at work",
    "definition_of_done": "Complete a real project unaided",
    "skill_type": "mixed",
    "availability": {"days_per_week": 4, "minutes_per_session": 30},
    "motivation": {"style": "gentle_nudges"},
    "formats": ["reading", "hands_on"],
    "data_permissions": [],
    "data_permissions_confirmed": True,
}


def test_new_capture_misses_everything() -> None:
    c = KickoffCapture()
    assert missing_fields(c)[0] == "goal"
    assert len(missing_fields(c)) == 8
    assert current_step(c) == "goal"


def test_complete_capture() -> None:
    c = KickoffCapture.model_validate(FULL)
    assert missing_fields(c) == []
    assert current_step(c) == "done"


def test_merge_applies_only_set_fields_and_never_erases() -> None:
    c = KickoffCapture.model_validate(FULL)
    update = KickoffCapture.model_validate(
        {"availability": {"minutes_per_session": 45}, "goal": None}
    )
    merged = merge_capture(c, update)
    assert merged.availability.minutes_per_session == 45
    assert merged.availability.days_per_week == 4  # nested sibling kept
    assert merged.goal == FULL["goal"]  # explicit null did not erase
    assert merged.skill_type is SkillType.mixed


def test_steps_progress() -> None:
    c = KickoffCapture.model_validate(
        {"goal": "g", "definition_of_done": "d", "skill_type": "procedural"}
    )
    assert current_step(c) == "time"
    c = merge_capture(
        c,
        KickoffCapture.model_validate(
            {"availability": {"days_per_week": 3, "minutes_per_session": 20}}
        ),
    )
    assert current_step(c) == "motivation"


def test_permissions_need_explicit_confirmation() -> None:
    c = KickoffCapture()
    merged = merge_capture(c, KickoffCapture.model_validate({"data_permissions": ["calendar"]}))
    assert merged.data_permissions == ["calendar"]
    assert not merged.data_permissions_confirmed
    assert "data_permissions_confirmed" in missing_fields(merged)
    declined = merge_capture(
        c,
        KickoffCapture.model_validate({"data_permissions": [], "data_permissions_confirmed": True}),
    )
    assert "data_permissions_confirmed" not in missing_fields(declined)
    assert declined.data_permissions == []


def test_course_title() -> None:
    assert course_title(KickoffCapture(title="  Short title ")) == "Short title"
    assert course_title(KickoffCapture(goal="g" * 100)).endswith("…")
    assert len(course_title(KickoffCapture(goal="g" * 100))) == 78
    assert course_title(KickoffCapture()) == "New course"
