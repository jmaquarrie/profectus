"""Spaced repetition with FSRS (the `fsrs` library), tuned for daily study.

No same-day learning steps: a class is studied once a day at most, so the first
review is scheduled straight onto FSRS's day-scale intervals.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from datetime import datetime

from fsrs import Card, Rating, Scheduler, State

DESIRED_RETENTION = 0.9

_STATE_NAME = {State.Learning: "learning", State.Review: "review", State.Relearning: "relearning"}
_NAME_STATE = {v: k for k, v in _STATE_NAME.items()}


@dataclass
class CardState:
    state: str = "new"
    stability: float | None = None
    difficulty: float | None = None
    due: datetime | None = None
    last_review: datetime | None = None
    reps: int = 0
    lapses: int = 0


def scheduler(*, fuzz: bool = True) -> Scheduler:
    return Scheduler(
        desired_retention=DESIRED_RETENTION,
        learning_steps=(),
        relearning_steps=(),
        enable_fuzzing=fuzz,
    )


def rating_for(correct: bool, dont_know: bool = False) -> Rating:
    if dont_know or not correct:
        return Rating.Again
    return Rating.Good


def review(
    state: CardState, correct: bool, now: datetime, *, dont_know: bool = False, fuzz: bool = True
) -> CardState:
    card = Card(
        state=_NAME_STATE.get(state.state, State.Learning),
        stability=state.stability,
        difficulty=state.difficulty,
        due=state.due or now,
        last_review=state.last_review,
    )
    rating = rating_for(correct, dont_know)
    card, _ = scheduler(fuzz=fuzz).review_card(card, rating, now)
    lapsed = rating == Rating.Again and state.state in ("review", "relearning")
    return CardState(
        state=_STATE_NAME[card.state],
        stability=card.stability,
        difficulty=card.difficulty,
        due=card.due,
        last_review=card.last_review,
        reps=state.reps + 1,
        lapses=state.lapses + (1 if lapsed else 0),
    )


def interleave[T, K: Hashable](items: Sequence[T], group: Callable[[T], K]) -> list[T]:
    """Round-robin across groups (e.g. topics), keeping each group's own order,
    so a review session mixes topics instead of drilling one at a time."""
    queues: dict[K, list[T]] = defaultdict(list)
    for it in items:
        queues[group(it)].append(it)
    out: list[T] = []
    while queues:
        for k in list(queues):
            out.append(queues[k].pop(0))
            if not queues[k]:
                del queues[k]
    return out
