"""Merge curriculum sources into one weighted topic map. Pure code, no LLM.

Each source lists its topics in teaching order. A topic's weight is the sum of
the weights of the sources that cover it (source kind times credibility), so topics
most sources agree on rank highest. Its position is the mean of its relative
position within each source, which gives a sensible overall teaching order.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from app.models.enums import SourceKind

Credibility = Literal["high", "medium", "low"]

KIND_WEIGHT: dict[SourceKind, float] = {
    SourceKind.syllabus: 1.0,
    SourceKind.textbook: 0.9,
    SourceKind.course: 0.8,
    SourceKind.other: 0.5,
}
CREDIBILITY_WEIGHT: dict[str, float] = {"high": 1.0, "medium": 0.7, "low": 0.4}

_ARTICLES = {"a", "an", "the"}
_NON_WORD = re.compile(r"[^a-z0-9]+")


def source_weight(kind: SourceKind, credibility: str) -> float:
    return round(KIND_WEIGHT[kind] * CREDIBILITY_WEIGHT.get(credibility, 0.4), 3)


def _stem(word: str) -> str:
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def normalise_topic(name: str) -> str:
    """Matching key: case, punctuation, articles and simple plurals ignored."""
    text = name.lower().replace("&", " and ")
    words = [w for w in _NON_WORD.split(text) if w]
    while words and words[0] in _ARTICLES:
        words = words[1:]
    return " ".join(_stem(w) for w in words)


def slugify(key: str) -> str:
    return key.replace(" ", "-")[:80] or "topic"


@dataclass(frozen=True)
class SourceInput:
    id: str
    weight: float
    topics: list[tuple[str, str | None]]  # (name, summary) in teaching order


@dataclass
class MergedTopic:
    key: str
    title: str
    summary: str | None
    weight: float  # 0..1, relative to the strongest topic
    agreement: float  # share of sources covering it, 0..1
    position: float  # 0 (start) .. 1 (end)
    sources: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "title": self.title,
            "summary": self.summary,
            "weight": self.weight,
            "agreement": self.agreement,
            "position": self.position,
            "sources": self.sources,
        }


def merge_sources(sources: list[SourceInput]) -> list[MergedTopic]:
    if not sources:
        return []
    raw_weight: dict[str, float] = defaultdict(float)
    positions: dict[str, list[tuple[float, float]]] = defaultdict(list)  # (pos, weight)
    titles: dict[str, list[tuple[float, str]]] = defaultdict(list)
    summaries: dict[str, list[tuple[float, str]]] = defaultdict(list)
    covered_by: dict[str, list[str]] = defaultdict(list)

    for src in sources:
        seen: set[str] = set()
        unique = []
        for name, summary in src.topics:
            key = normalise_topic(name)
            if key and key not in seen:
                seen.add(key)
                unique.append((key, name.strip(), summary))
        span = max(len(unique) - 1, 1)
        for i, (key, title, summary) in enumerate(unique):
            raw_weight[key] += src.weight
            positions[key].append((i / span if len(unique) > 1 else 0.0, src.weight))
            titles[key].append((src.weight, title))
            if summary:
                summaries[key].append((src.weight, summary.strip()))
            covered_by[key].append(src.id)

    top = max(raw_weight.values())
    merged = []
    for key, w in raw_weight.items():
        pos_total = sum(pw for _, pw in positions[key]) or 1.0
        position = sum(p * pw for p, pw in positions[key]) / pos_total
        merged.append(
            MergedTopic(
                key=slugify(key),
                title=max(titles[key], key=lambda t: t[0])[1],
                summary=max(summaries[key], key=lambda t: t[0])[1] if summaries[key] else None,
                weight=round(w / top, 3),
                agreement=round(len(covered_by[key]) / len(sources), 3),
                position=round(position, 3),
                sources=covered_by[key],
            )
        )
    merged.sort(key=lambda t: (t.position, -t.weight, t.key))
    return merged
