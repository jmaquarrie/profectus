import pytest

from app.domain.topic_map import (
    SourceInput,
    merge_sources,
    normalise_topic,
    source_weight,
)
from app.models.enums import SourceKind


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("The Basics", "basics"),
        ("Rules & Exceptions", "rules and exceptions"),
        ("Core Concepts", "core concept"),
        ("  Topic-One ", "topic one"),
    ],
)
def test_normalise_matches_variants(a: str, b: str) -> None:
    assert normalise_topic(a) == normalise_topic(b)


def test_normalise_keeps_double_s() -> None:
    assert normalise_topic("Process") == "process"


def test_source_weight() -> None:
    assert source_weight(SourceKind.syllabus, "high") == 1.0
    assert source_weight(SourceKind.textbook, "medium") == 0.63
    assert source_weight(SourceKind.other, "unknown") == 0.2


def t(*names: str) -> list[tuple[str, str | None]]:
    return [(n, None) for n in names]


def test_merge_weights_agreement_and_order() -> None:
    sources = [
        SourceInput("s1", 1.0, t("Foundations", "Topic B", "Topic C", "Capstone")),
        SourceInput("s2", 0.9, t("Foundations", "Topic B", "Topic D")),
        SourceInput("s3", 0.5, t("The foundations", "Topic C")),
    ]
    merged = {m.key: m for m in merge_sources(sources)}

    found = merged["foundation"]
    assert found.weight == 1.0  # covered by all, strongest
    assert found.agreement == 1.0
    assert found.position == 0.0
    assert found.sources == ["s1", "s2", "s3"]
    assert found.title == "Foundations"  # title from the heaviest source

    assert merged["topic-b"].weight == round(1.9 / 2.4, 3)
    assert merged["topic-d"].agreement == round(1 / 3, 3)
    assert merged["capstone"].position == 1.0

    order = [m.key for m in merge_sources(sources)]
    assert order[0] == "foundation"
    # capstone and topic-d both sit at the end of their sources; heavier first.
    assert order[-2:] == ["capstone", "topic-d"]


def test_duplicates_within_a_source_count_once() -> None:
    merged = merge_sources([SourceInput("s1", 1.0, t("A topic", "a topics", "Other"))])
    assert [m.key for m in merged] == ["topic", "other"]
    assert all(m.agreement == 1.0 for m in merged)


def test_summary_kept_and_empty_input() -> None:
    merged = merge_sources([SourceInput("s1", 1.0, [("X", "What X is")])])
    assert merged[0].summary == "What X is"
    assert merge_sources([]) == []
