"""Minimal, subject-agnostic fixtures for domain tests."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.versioning import create_versioned
from app.models import Course, CourseClass, Milestone, Topic, User
from app.models.enums import DreyfusLevel


def make_course_tree(db: Session) -> tuple[Course, Milestone, Topic, CourseClass]:
    user = User(name="Learner", email="learner@example.org")
    db.add(user)
    db.flush()
    course = create_versioned(
        db, Course(user_id=user.id, title="Course A"), actor="user", reason="Kickoff"
    )
    ms = create_versioned(
        db,
        Milestone(
            course_id=course.id,
            order=1,
            level_from=DreyfusLevel.novice,
            level_to=DreyfusLevel.beginner,
        ),
        actor="architect",
        reason="Initial plan",
    )
    topic = create_versioned(
        db, Topic(milestone_id=ms.id, title="Topic 1", order=1), actor="architect", reason="Plan"
    )
    cls = create_versioned(
        db,
        CourseClass(topic_id=topic.id, order=1, title="Class 1"),
        actor="architect",
        reason="Plan",
    )
    db.commit()
    return course, ms, topic, cls
