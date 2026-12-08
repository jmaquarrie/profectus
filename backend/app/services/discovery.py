"""Curriculum discovery: Hermes researches sources; code builds the topic map."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.discovery import DiscoveryResult
from app.domain.topic_map import SourceInput, merge_sources, source_weight
from app.domain.versioning import create_versioned
from app.llm.client import LLMClient
from app.models import Course, CurriculumSource, TopicMap

ACTOR = "scout"
REASON = "Curriculum discovery at course kickoff"


def run_discovery(db: Session, llm: LLMClient, course: Course) -> TopicMap:
    variables = {
        "goal": course.goal,
        "why": course.settings.get("why"),
        "definition_of_done": course.definition_of_done,
        "skill_type": course.skill_type.value if course.skill_type else "unknown",
    }
    course_id = course.id
    db.commit()  # no open transaction during the (long) research call

    result = llm.structured(
        "curriculum/discover",
        DiscoveryResult,
        variables=variables,
        actor=ACTOR,
        course_id=course_id,
        max_tokens=16000,
    )

    inputs = []
    for src in result.sources:
        weight = source_weight(src.kind, src.credibility)
        row = create_versioned(
            db,
            CurriculumSource(
                course_id=course_id,
                title=src.title,
                url=src.url,
                kind=src.kind,
                weight=weight,
                why_chosen=src.why_chosen,
            ),
            actor=ACTOR,
            reason=REASON,
            summary=f"Added curriculum source: {src.title}",
        )
        inputs.append(
            SourceInput(
                id=str(row.id), weight=weight, topics=[(t.name, t.summary) for t in src.topics]
            )
        )

    topics = merge_sources(inputs)
    topic_map = create_versioned(
        db,
        TopicMap(course_id=course_id, topics=[t.as_dict() for t in topics]),
        actor=ACTOR,
        reason=REASON,
        summary=f"Built a topic map of {len(topics)} topics from {len(inputs)} sources",
    )
    db.commit()
    return topic_map
