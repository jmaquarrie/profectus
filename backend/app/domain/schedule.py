"""Turn weekly capacity into study days, class dates and a forecast. Pure code."""

from __future__ import annotations

import math
from collections.abc import Iterator
from datetime import date, timedelta

# Which weekdays (0 = Monday) to study on, spread through the week.
STUDY_WEEKDAYS: dict[int, tuple[int, ...]] = {
    1: (0,),
    2: (0, 3),
    3: (0, 2, 4),
    4: (0, 1, 3, 4),
    5: (0, 1, 2, 3, 4),
    6: (0, 1, 2, 3, 4, 5),
    7: (0, 1, 2, 3, 4, 5, 6),
}
GATE_BUFFER_DAYS = 7  # time for the gate exam and capstone after the last class


def sessions_per_class(class_minutes: int, minutes_per_session: int) -> int:
    return max(1, math.ceil(class_minutes / max(minutes_per_session, 1)))


def study_days(start: date, days_per_week: int) -> Iterator[date]:
    """Study days on or after `start`."""
    weekdays = STUDY_WEEKDAYS[min(max(days_per_week, 1), 7)]
    day = start
    while True:
        if day.weekday() in weekdays:
            yield day
        day += timedelta(days=1)


def schedule_classes(
    n_classes: int, start: date, days_per_week: int, per_class_sessions: int = 1
) -> list[date]:
    """Date each class starts on, one study session at a time."""
    days = study_days(start, days_per_week)
    out = []
    for _ in range(n_classes):
        out.append(next(days))
        for _ in range(per_class_sessions - 1):
            next(days)
    return out


def forecast_gate_date(class_dates: list[date]) -> date | None:
    return class_dates[-1] + timedelta(days=GATE_BUFFER_DAYS) if class_dates else None


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def reschedule_overdue(
    pending: list[date | None],
    today: date,
    days_per_week: int,
    per_class_sessions: int = 1,
    *,
    studied_today: bool = False,
) -> list[date] | None:
    """New dates for the unfinished classes (in teaching order) if any is overdue.

    Missed classes are not dropped or doubled up: the remaining plan slides along
    onto the next study days, from today (or tomorrow if a class was already
    done today). Returns None when nothing is overdue.
    """
    if not any(d is not None and d < today for d in pending):
        return None
    start = today + timedelta(days=1) if studied_today else today
    return schedule_classes(len(pending), start, days_per_week, per_class_sessions)
