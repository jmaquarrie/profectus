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
