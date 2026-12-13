"""Helpers that walk a course through the kickoff flow with scripted LLM replies.

All content is neutral placeholder text: nothing here is about any subject.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.llm.fake import FakeProvider


def complete_kickoff(client: TestClient, fake: FakeProvider) -> str:
    cid = str(client.post("/api/courses").json()["id"])
    fake.queue(
        json.dumps(
            {
                "reply": "All captured.",
                "updates": {
                    "title": "Course A",
                    "goal": "Goal A",
                    "definition_of_done": "Done A",
                    "skill_type": "conceptual",
                    "availability": {"days_per_week": 4, "minutes_per_session": 30},
                    "motivation": {"style": "gentle_nudges"},
                    "formats": ["reading"],
                    "data_permissions": [],
                    "data_permissions_confirmed": True,
                },
            }
        )
    )
    assert (
        client.post(f"/api/courses/{cid}/kickoff/messages", json={"content": "hi"}).status_code
        == 200
    )
    assert client.post(f"/api/courses/{cid}/kickoff/complete").status_code == 200
    return cid


def discovery_reply(n_topics: int = 12) -> str:
    def topics(names: list[str]) -> list[dict[str, str]]:
        return [{"name": n, "summary": f"About {n}"} for n in names]

    all_names = [f"Topic {i}" for i in range(1, n_topics + 1)]
    return json.dumps(
        {
            "sources": [
                {
                    "title": "Syllabus A",
                    "url": "https://example.org/syllabus",
                    "kind": "syllabus",
                    "publisher": "Body A",
                    "credibility": "high",
                    "why_chosen": "The recognised standard.",
                    "topics": topics(all_names),
                },
                {
                    "title": "Textbook B",
                    "url": "https://example.org/book",
                    "kind": "textbook",
                    "credibility": "high",
                    "why_chosen": "Widely adopted.",
                    "topics": topics(all_names[: n_topics - 2]),
                },
                {
                    "title": "Course C",
                    "url": "ftp://not-allowed",
                    "kind": "course",
                    "credibility": "medium",
                    "why_chosen": "Clear open course.",
                    "topics": topics(all_names[::2]),
                },
            ]
        }
    )


def diagnostic_reply(topic_keys: list[str], *, correct_index: int = 0) -> str:
    items = []
    for key in topic_keys:
        for difficulty in ("basic", "advanced"):
            items.append(
                {
                    "topic_key": key,
                    "difficulty": difficulty,
                    "prompt": f"{difficulty} question on {key}?",
                    "options": ["Right", "Wrong 1", "Wrong 2", "Wrong 3"],
                    "correct_index": correct_index,
                    "explanation": "Because.",
                }
            )
    return json.dumps({"items": items})


def through_discovery(client: TestClient, fake: FakeProvider) -> tuple[str, list[str]]:
    cid = complete_kickoff(client, fake)
    fake.queue(discovery_reply())
    body = client.post(f"/api/courses/{cid}/discovery").json()
    return cid, [t["key"] for t in body["topic_map"]["topics"]]


def through_diagnostic(client: TestClient, fake: FakeProvider) -> str:
    cid, keys = through_discovery(client, fake)
    fake.queue(diagnostic_reply(keys))
    diag = client.post(f"/api/courses/{cid}/diagnostic").json()["diagnostic"]
    answers = {
        it["id"]: it["options"].index("Right") if i % 3 else None
        for i, it in enumerate(diag["items"])
    }
    r = client.post(f"/api/courses/{cid}/diagnostic/answers", json={"answers": answers})
    assert r.status_code == 200, r.text
    return cid


def plan_reply(n_topics: int = 30, keys: list[str] | None = None, *, bloom: str = "apply") -> str:
    keys = keys or []
    topics = []
    for i in range(n_topics):
        topics.append(
            {
                "title": f"Planned topic {i + 1}",
                "summary": "Summary.",
                "source_topic_keys": [keys[i]] if i < len(keys) else [],
                "objectives": [
                    {"statement": f"Explain idea {i + 1}", "bloom_level": "understand"},
                    {"statement": f"Use idea {i + 1}", "bloom_level": bloom},
                ],
                "classes": [{"title": f"Class {i + 1}.1"}, {"title": f"Class {i + 1}.2"}],
            }
        )
    return json.dumps(
        {
            "title": "Milestone A",
            "rationale": "Why this order.",
            "topics": topics,
            "capstone_brief": "A realistic whole task.",
        }
    )


def topic_keys(client: TestClient, cid: str) -> list[str]:
    return [t["key"] for t in client.get(f"/api/courses/{cid}").json()["topic_map"]["topics"]]


def through_plan(client: TestClient, fake: FakeProvider, n_topics: int = 30) -> str:
    cid = through_diagnostic(client, fake)
    fake.queue(plan_reply(n_topics, topic_keys(client, cid)))
    draft = client.post(f"/api/courses/{cid}/plan", json={}).json()["plan"]["draft_id"]
    r = client.post(f"/api/courses/{cid}/plan/accept", json={"draft_id": draft})
    assert r.status_code == 200, r.text
    return cid


def material_reply(**overrides: object) -> str:
    body: dict[str, object] = {
        "summary": "What this class achieves.",
        "sources": [
            {"title": "Source one", "url": "https://example.org/one"},
            {"title": "Source two", "url": "https://example.org/two"},
        ],
        "sections": [
            {
                "heading": "The idea",
                "body": "A paragraph.\n- a point\n- **another**",
                "sources": [1],
            },
            {"heading": "Why it matters", "body": "Another paragraph.", "sources": [1, 2]},
        ],
        "worked_example": {
            "title": "A worked example",
            "scenario": "You have {a} of one thing and {b} of another.",
            "given": {"a": 120, "b": 30},
            "steps": [
                {"text": "Add them", "calc": "a + b", "name": "total", "decimals": 0},
                {
                    "text": "Find the share of the first",
                    "calc": "a / total * 100",
                    "unit": "%",
                    "decimals": 1,
                },
            ],
            "takeaway": "Shares come from the total.",
        },
        "activity": {
            "asset_type_key": "quiz_mcq",
            "title": "Practice",
            "instructions": "Try these.",
            "items": [
                {
                    "kind": "mcq",
                    "objective": 1,
                    "prompt": "Practice question one?",
                    "options": ["Right", "Wrong"],
                    "correct_index": 0,
                    "misconceptions": [None, "Practice slip"],
                    "explanation": "Because.",
                },
                {
                    "kind": "numeric",
                    "objective": 2,
                    "prompt": "What is {x} times {y}?",
                    "values": {"x": 12, "y": 4},
                    "formula": "x * y",
                    "decimals": 0,
                    "explanation": "Multiply.",
                },
            ],
        },
        "homework": {
            "title": "Apply it",
            "instructions": "Use it on something real.",
            "due_in_days": 2,
        },
    }
    body.update(overrides)
    return json.dumps(body)


def check_reply(n: int = 3) -> str:
    items: list[dict[str, object]] = []
    for i in range(n):
        items.append(
            {
                "kind": "mcq",
                "objective": 1 + i % 2,
                "prompt": f"Check question {i + 1}?",
                "options": ["Right", "Plausible", "Unlikely"],
                "correct_index": 0,
                "misconceptions": [None, f"Misconception {i + 1}", None],
                "explanation": "Because.",
            }
        )
    items.append(
        {
            "kind": "numeric",
            "objective": 2,
            "prompt": "Take {p} and add {q}.",
            "values": {"p": 1000, "q": 234.5},
            "formula": "p + q",
            "decimals": 1,
            "misconception": "Subtracted",
            "explanation": "Add.",
        }
    )
    return json.dumps({"items": items})
