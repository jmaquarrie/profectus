import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.versioning import (
    VersioningError,
    apply_change,
    diff_fields,
    make_ref,
    new_class_version,
    record_change,
    require_reason,
)
from app.models import ChangelogEntry, ClassVersion, Topic
from app.models.enums import TopicStatus
from tests.factories import make_course_tree


def entries(db: Session) -> list[ChangelogEntry]:
    return list(db.scalars(select(ChangelogEntry).order_by(ChangelogEntry.created_at)))


def test_require_reason() -> None:
    assert require_reason("  because  ") == "because"
    for bad in (None, "", "   "):
        with pytest.raises(VersioningError):
            require_reason(bad)


def test_create_versioned_logs_with_course(db: Session) -> None:
    course, _, topic, _ = make_course_tree(db)
    assert (topic.version, topic.created_by, topic.reason) == (1, "architect", "Plan")
    log = entries(db)
    assert len(log) == 4  # course, milestone, topic, class
    topic_entry = next(e for e in log if e.ref == make_ref(topic))
    assert topic_entry.course_id == course.id  # resolved through the milestone
    assert topic_entry.version == 1


def test_apply_change_bumps_version_and_logs(db: Session) -> None:
    course, _, topic, _ = make_course_tree(db)
    entry = apply_change(
        db,
        topic,
        {"title": "Topic 1 (revised)", "status": TopicStatus.active},
        actor="user",
        reason="Clearer title",
    )
    db.commit()
    assert entry is not None
    assert (topic.version, topic.created_by, topic.reason) == (2, "user", "Clearer title")
    assert entry.summary == "Updated Topic (status, title)"
    assert (entry.version, entry.course_id, entry.created_by) == (2, course.id, "user")


def test_apply_change_noop_writes_nothing(db: Session) -> None:
    _, _, topic, _ = make_course_tree(db)
    before = len(entries(db))
    assert apply_change(db, topic, {"title": topic.title}, actor="user", reason="x") is None
    assert topic.version == 1 and len(entries(db)) == before


def test_apply_change_rejects_bookkeeping_and_unknown_fields(db: Session) -> None:
    _, _, topic, _ = make_course_tree(db)
    with pytest.raises(VersioningError, match="managed"):
        diff_fields(topic, {"version": 9})
    with pytest.raises(VersioningError, match="no field"):
        diff_fields(topic, {"colour": "red"})
    with pytest.raises(VersioningError, match="reason"):
        apply_change(db, topic, {"title": "t"}, actor="user", reason="")
    with pytest.raises(VersioningError, match="actor"):
        apply_change(db, topic, {"title": "t"}, actor=" ", reason="r")


def test_guard_blocks_unversioned_edits(db: Session) -> None:
    _, _, topic, _ = make_course_tree(db)
    topic.title = "sneaky edit"
    with pytest.raises(VersioningError, match="without a new version"):
        db.flush()
    db.rollback()
    fresh = db.get(Topic, topic.id)
    assert fresh is not None and fresh.title == "Topic 1"


def test_new_class_version_snapshots_and_points(db: Session) -> None:
    _, _, _, cls = make_course_tree(db)
    v1 = new_class_version(db, cls, {"warm_up": []}, actor="author", reason="First draft")
    v2 = new_class_version(db, cls, {"warm_up": ["q"]}, actor="author", reason="Added warm-up")
    db.commit()
    assert (v1.version, v2.version) == (1, 2)
    assert cls.current_version_id == v2.id
    assert cls.version == 3  # created (1) + two content versions
    versions = db.scalars(select(ClassVersion).where(ClassVersion.class_id == cls.id)).all()
    assert len(versions) == 2
    (latest,) = [e for e in entries(db) if e.ref == make_ref(v2)]
    assert latest.summary == "New content for class 'Class 1' (v2)"


def test_record_change_requires_reason(db: Session) -> None:
    with pytest.raises(VersioningError):
        record_change(db, summary="s", reason=" ", actor="user")
