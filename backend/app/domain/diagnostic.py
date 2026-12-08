"""Diagnostic test: topic selection, item checks, and scoring. Pure code.

The LLM writes the questions; code picks the topics, validates and shuffles the
items, and computes every score and starting level.
"""

from __future__ import annotations

import random
import uuid
from collections import defaultdict
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import DreyfusLevel

Difficulty = Literal["basic", "advanced"]
DIFFICULTY_WEIGHT: dict[str, int] = {"basic": 1, "advanced": 2}


class DraftItem(BaseModel):
    topic_key: str
    difficulty: Difficulty
    prompt: str = Field(min_length=1)
    options: list[str] = Field(min_length=3, max_length=5)
    correct_index: int = Field(ge=0)
    explanation: str = ""


class DiagnosticDraft(BaseModel):
    items: list[DraftItem] = Field(min_length=1)


def select_topics(topics: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """The `limit` heaviest topics, returned in teaching order."""
    ranked = sorted(enumerate(topics), key=lambda it: (-float(it[1]["weight"]), it[0]))
    keep = sorted(ranked[:limit], key=lambda it: it[0])
    return [t for _, t in keep]


def item_problems(item: DraftItem, topic_keys: set[str]) -> list[str]:
    problems = []
    if item.topic_key not in topic_keys:
        problems.append(f"unknown topic {item.topic_key!r}")
    opts = [o.strip() for o in item.options]
    if any(not o for o in opts):
        problems.append("empty option")
    if len({o.lower() for o in opts}) != len(opts):
        problems.append("duplicate options")
    if item.correct_index >= len(opts):
        problems.append("correct_index out of range")
    return problems


def prepare_items(
    draft: DiagnosticDraft, topic_order: list[str], rng: random.Random | None = None
) -> list[dict[str, Any]]:
    """Drop invalid items, keep one per (topic, difficulty), shuffle options, order by topic."""
    rng = rng or random.Random()
    topic_keys = set(topic_order)
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for item in draft.items:
        slot = (item.topic_key, item.difficulty)
        if item_problems(item, topic_keys) or slot in seen:
            continue
        seen.add(slot)
        order = list(range(len(item.options)))
        rng.shuffle(order)
        out.append(
            {
                "id": uuid.uuid4().hex[:12],
                "topic_key": item.topic_key,
                "difficulty": item.difficulty,
                "prompt": item.prompt.strip(),
                "options": [item.options[i].strip() for i in order],
                "correct_index": order.index(item.correct_index),
                "explanation": item.explanation.strip(),
            }
        )
    rank = {k: i for i, k in enumerate(topic_order)}
    out.sort(key=lambda it: (rank[it["topic_key"]], DIFFICULTY_WEIGHT[it["difficulty"]]))
    return out


def coverage(items: list[dict[str, Any]], topic_keys: set[str]) -> float:
    covered = {it["topic_key"] for it in items}
    return len(covered & topic_keys) / len(topic_keys) if topic_keys else 0.0


def public_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the learner sees while taking the test: no answer key."""
    return [{k: it[k] for k in ("id", "topic_key", "prompt", "options")} for it in items]


def level_for(basic: bool | None, advanced: bool | None) -> DreyfusLevel:
    """Starting level from one basic and one advanced item (None = no such item).

    The diagnostic tops out at intermediate. Placement is conservative: an
    advanced answer right with the basic one wrong reads as a lucky guess.
    """
    if basic and advanced:
        return DreyfusLevel.intermediate
    if basic or (advanced and basic is None):
        return DreyfusLevel.beginner
    return DreyfusLevel.novice


def score(items: list[dict[str, Any]], answers: dict[str, int | None]) -> dict[str, Any]:
    """Per-topic results. Unanswered or 'don't know' (None) count as wrong."""
    by_topic: dict[str, dict[str, bool]] = defaultdict(dict)
    for it in items:
        given = answers.get(it["id"])
        by_topic[it["topic_key"]][it["difficulty"]] = given == it["correct_index"]
    results: dict[str, Any] = {}
    for topic, marks in by_topic.items():
        weight = sum(DIFFICULTY_WEIGHT[d] for d in marks)
        earned = sum(DIFFICULTY_WEIGHT[d] for d, ok in marks.items() if ok)
        results[topic] = {
            "level": level_for(marks.get("basic"), marks.get("advanced")).value,
            "score": round(earned / weight, 3),
            "correct": sum(marks.values()),
            "total": len(marks),
        }
    return results
