from datetime import date

import pytest

from app.domain.schedule import (
    forecast_gate_date,
    schedule_classes,
    sessions_per_class,
    study_days,
    week_start,
)

MON = date(2026, 12, 7)  # a Monday


def test_sessions_per_class() -> None:
    assert sessions_per_class(30, 30) == 1
    assert sessions_per_class(30, 45) == 1
    assert sessions_per_class(30, 15) == 2
    assert sessions_per_class(30, 20) == 2


@pytest.mark.parametrize(
    ("days", "weekdays"), [(1, [0]), (3, [0, 2, 4]), (4, [0, 1, 3, 4]), (7, list(range(7)))]
)
def test_study_days_pattern(days: int, weekdays: list[int]) -> None:
    gen = study_days(MON, days)
    first_week = [next(gen) for _ in range(days)]
    assert [d.weekday() for d in first_week] == weekdays
    assert next(gen) == date(2026, 12, 14)  # next Monday


def test_study_days_out_of_range_is_clamped() -> None:
    assert next(study_days(MON, 0)) == MON
    assert len({next(study_days(MON, 99)).weekday()}) == 1


def test_schedule_and_forecast() -> None:
    dates = schedule_classes(8, MON, 4)  # 4 a week -> two weeks
    assert dates[0] == MON and dates[-1] == date(2026, 12, 18)
    assert forecast_gate_date(dates) == date(2026, 12, 25)
    # Short sessions: each class takes two study days.
    slow = schedule_classes(4, MON, 4, per_class_sessions=2)
    assert slow == [date(2026, 12, 7), date(2026, 12, 10), date(2026, 12, 14), date(2026, 12, 17)]
    assert forecast_gate_date([]) is None


def test_starting_mid_week() -> None:
    wed = date(2026, 12, 9)
    assert schedule_classes(2, wed, 3) == [wed, date(2026, 12, 11)]
    assert week_start(wed) == MON


def test_reschedule_overdue_slides_the_plan_along() -> None:
    from app.domain.schedule import reschedule_overdue

    wed, thu, fri = date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)
    sun, mon = date(2026, 12, 13), date(2026, 12, 14)
    pending = [wed, fri, mon]
    # Nothing overdue on Wednesday itself.
    assert reschedule_overdue(pending, wed, 3) is None
    # On Sunday (not a study day for 3 a week), everything moves from Monday.
    assert reschedule_overdue(pending, sun, 3) == [mon, date(2026, 12, 16), date(2026, 12, 18)]
    # Done one today already: start tomorrow.
    assert reschedule_overdue([wed, fri], thu, 7, studied_today=True) == [fri, date(2026, 12, 12)]
    # Two sessions per class keep their spacing.
    assert reschedule_overdue([wed, fri], fri, 5, 2) == [fri, date(2026, 12, 15)]
