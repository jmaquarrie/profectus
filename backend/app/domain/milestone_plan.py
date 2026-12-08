"""Milestone plans: the Architect's structured output and code-side checks."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.domain.topic_map import normalise_topic
from app.models.enums import BloomLevel, DreyfusLevel

LADDER = list(DreyfusLevel)
LEVEL_RANK = {lvl.value: i for i, lvl in enumerate(LADDER)}
HIGHER_ORDER = {BloomLevel.apply, BloomLevel.analyse, BloomLevel.evaluate, BloomLevel.create}


class PlannedObjective(BaseModel):
    statement: str = Field(min_length=1)
    bloom_level: BloomLevel


class PlannedClass(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    focus: str | None = None


class PlannedTopic(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    summary: str | None = None
    source_topic_keys: list[str] = Field(default_factory=list)
    objectives: list[PlannedObjective] = Field(min_length=1, max_length=8)
    classes: list[PlannedClass] = Field(min_length=1, max_length=5)


class MilestonePlan(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    rationale: str = Field(min_length=1, description="Why this scope and order, for the learner")
    topics: list[PlannedTopic] = Field(min_length=1)
    capstone_brief: str = Field(min_length=1)


@dataclass
class PlanCheck:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def overall_level(results: dict[str, Any], weights: dict[str, float]) -> DreyfusLevel:
    """Placement: topic-weighted mean of diagnosed levels, rounded down."""
    total = sum(weights.get(k, 0.0) for k in results)
    if not results or total <= 0:
        return DreyfusLevel.novice
    mean = sum(LEVEL_RANK[r["level"]] * weights.get(k, 0.0) for k, r in results.items()) / total
    return LADDER[min(int(mean), LEVEL_RANK["intermediate"])]


def next_level(level: DreyfusLevel) -> DreyfusLevel:
    return LADDER[min(LEVEL_RANK[level.value] + 1, len(LADDER) - 1)]


def check_plan(
    plan: MilestonePlan,
    topic_map: list[dict[str, Any]],
    *,
    min_topics: int,
    max_topics: int,
    must_cover: int = 10,
) -> PlanCheck:
    check = PlanCheck()
    n = len(plan.topics)
    if not min_topics <= n <= max_topics:
        check.errors.append(f"plan has {n} topics; it needs between {min_topics} and {max_topics}")

    dupes = [t for t, c in Counter(normalise_topic(t.title) for t in plan.topics).items() if c > 1]
    if dupes:
        check.errors.append(f"duplicate topics: {', '.join(sorted(dupes))}")

    known = {t["key"] for t in topic_map}
    unknown = sorted({k for t in plan.topics for k in t.source_topic_keys} - known)
    if unknown:
        check.warnings.append(f"ignored unknown topic-map keys: {', '.join(unknown[:5])}")

    blooms = [o.bloom_level for t in plan.topics for o in t.objectives]
    if not any(b in HIGHER_ORDER for b in blooms):
        check.errors.append("no objective goes beyond remember/understand")

    classes = sum(len(t.classes) for t in plan.topics)
    if classes < n * 1.5:
        check.warnings.append(f"only {classes} classes for {n} topics (aim for about 2 each)")

    heaviest = sorted(topic_map, key=lambda t: -float(t["weight"]))[:must_cover]
    referenced = {k for t in plan.topics for k in t.source_topic_keys}
    titles = {normalise_topic(t.title) for t in plan.topics}
    missed = [
        t["title"]
        for t in heaviest
        if t["key"] not in referenced and normalise_topic(t["title"]) not in titles
    ]
    if missed:
        check.warnings.append(f"high-agreement topics not covered: {', '.join(missed)}")
    return check
