"""Versioning and changelog: the one way to change content that agents can touch.

Every change to a `Versioned` row bumps its version, records who made it
(`created_by` = author of the current version: "user", an agent name, or
"system") and why, and writes a ChangelogEntry the learner can see.

    create_versioned(db, topic, actor="architect", reason="...", summary="Added topic")
    apply_change(db, topic, {"title": "..."}, actor="user", reason="Renamed for clarity")
    new_class_version(db, cls, content, actor="author", reason="Added a worked example")

`install_version_guard()` makes the rule enforceable: a flush that modifies a
Versioned row without going through these helpers raises VersioningError.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy import event, func, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Versioned
from app.models.course import ClassVersion, CourseClass, Milestone, Topic
from app.models.provenance import ChangelogEntry

_BOOKKEEPING = frozenset({"version", "created_by", "reason", "updated_at", "created_at"})
# Figures derived from the learner's attempts, recomputed by code; not authored content.
COMPUTED = frozenset({"mastery_pct"})


class VersioningError(RuntimeError):
    pass


# --- pure helpers ---------------------------------------------------------------


def require_reason(reason: str | None) -> str:
    if reason is None or not reason.strip():
        raise VersioningError("Every change needs a reason.")
    return reason.strip()


def require_actor(actor: str | None) -> str:
    if actor is None or not actor.strip():
        raise VersioningError("Every change needs an actor (user, system or agent name).")
    return actor.strip()


def make_ref(obj: Any) -> str:
    """Stable reference to a row, e.g. 'topics:5f0c…'."""
    state = inspect(obj)
    pk = state.identity or tuple(getattr(obj, c.key) for c in state.mapper.primary_key)
    return f"{obj.__tablename__}:{':'.join(str(v) for v in pk)}"


def diff_fields(obj: Any, changes: Mapping[str, Any]) -> dict[str, tuple[Any, Any]]:
    """Fields whose value would actually change. Unknown or bookkeeping fields raise."""
    columns = {c.key for c in inspect(type(obj)).column_attrs}
    out: dict[str, tuple[Any, Any]] = {}
    for key, new in changes.items():
        if key not in columns:
            raise VersioningError(f"{type(obj).__name__} has no field {key!r}")
        if key in _BOOKKEEPING or key == "id":
            raise VersioningError(f"{key!r} is managed by the versioning helpers")
        old = getattr(obj, key)
        if old != new:
            out[key] = (old, new)
    return out


def summarise_diff(obj: Any, diff: Mapping[str, tuple[Any, Any]]) -> str:
    return f"Updated {type(obj).__name__} ({', '.join(sorted(diff))})"


# --- write helpers --------------------------------------------------------------


def _course_id_of(db: Session, obj: Any) -> uuid.UUID | None:
    """Best effort: the course a row belongs to, for filtering the changelog."""
    if hasattr(obj, "course_id"):
        return obj.course_id  # type: ignore[no-any-return]
    if isinstance(obj, Milestone):
        return obj.course_id
    if isinstance(obj, Topic):
        return db.scalar(select(Milestone.course_id).where(Milestone.id == obj.milestone_id))
    if isinstance(obj, CourseClass):
        topic = db.get(Topic, obj.topic_id)
        return _course_id_of(db, topic) if topic else None
    return None


def record_change(
    db: Session,
    *,
    summary: str,
    reason: str,
    actor: str,
    ref: str | None = None,
    course_id: uuid.UUID | None = None,
    version: int | None = None,
) -> ChangelogEntry:
    entry = ChangelogEntry(
        summary=summary,
        reason=require_reason(reason),
        created_by=require_actor(actor),
        ref=ref,
        course_id=course_id,
        version=version,
    )
    db.add(entry)
    return entry


def create_versioned[V: Versioned](
    db: Session,
    obj: V,
    *,
    actor: str,
    reason: str,
    summary: str | None = None,
    course_id: uuid.UUID | None = None,
    log: bool = True,
) -> V:
    """Insert a row as version 1. With log=False the caller writes one summary
    changelog entry for a bulk change instead (the row still has actor/reason)."""
    obj.version = 1
    obj.created_by = require_actor(actor)
    obj.reason = require_reason(reason)
    db.add(obj)
    db.flush()
    if not log:
        return obj
    record_change(
        db,
        summary=summary or f"Created {type(obj).__name__}",
        reason=reason,
        actor=actor,
        ref=make_ref(obj),
        course_id=course_id or _course_id_of(db, obj),
        version=1,
    )
    return obj


def apply_change(
    db: Session,
    obj: Versioned,
    changes: Mapping[str, Any],
    *,
    actor: str,
    reason: str,
    summary: str | None = None,
    course_id: uuid.UUID | None = None,
    log: bool = True,
) -> ChangelogEntry | None:
    """Apply field changes as a new version. Returns None if nothing changed.

    log=False still versions the row (actor and reason) but skips the changelog:
    for routine progress such as a class being completed."""
    reason, actor = require_reason(reason), require_actor(actor)
    diff = diff_fields(obj, changes)
    if not diff:
        return None
    for key, (_, new) in diff.items():
        setattr(obj, key, new)
    obj.version = (obj.version or 0) + 1
    obj.created_by = actor
    obj.reason = reason
    db.flush()
    if not log:
        return None
    return record_change(
        db,
        summary=summary or summarise_diff(obj, diff),
        reason=reason,
        actor=actor,
        ref=make_ref(obj),
        course_id=course_id or _course_id_of(db, obj),
        version=obj.version,
    )


def new_class_version(
    db: Session,
    course_class: CourseClass,
    content: dict[str, Any],
    *,
    actor: str,
    reason: str,
    summary: str | None = None,
) -> ClassVersion:
    """Snapshot new class content and point the class at it."""
    reason, actor = require_reason(reason), require_actor(actor)
    latest = db.scalar(
        select(func.max(ClassVersion.version)).where(ClassVersion.class_id == course_class.id)
    )
    cv = ClassVersion(
        class_id=course_class.id,
        version=(latest or 0) + 1,
        content=content,
        reason=reason,
        created_by=actor,
    )
    db.add(cv)
    db.flush()
    course_class.current_version_id = cv.id
    course_class.version = (course_class.version or 0) + 1
    course_class.created_by = actor
    course_class.reason = reason
    db.flush()
    record_change(
        db,
        summary=summary or f"New content for class '{course_class.title}' (v{cv.version})",
        reason=reason,
        actor=actor,
        ref=make_ref(cv),
        course_id=_course_id_of(db, course_class),
        version=cv.version,
    )
    return cv


# --- enforcement ----------------------------------------------------------------


def _check_versioned_updates(session: Session, *_: Any) -> None:
    for obj in session.dirty:
        if not isinstance(obj, Versioned) or not session.is_modified(obj):
            continue
        state = inspect(obj)
        changed = {a.key for a in state.attrs if a.history.has_changes()}
        if not changed - _BOOKKEEPING - COMPUTED:
            continue
        if "version" not in changed:
            raise VersioningError(
                f"{type(obj).__name__} changed ({', '.join(sorted(changed))}) without a new "
                "version; use app.domain.versioning.apply_change()"
            )
        if not obj.reason:
            raise VersioningError(f"{type(obj).__name__} changed without a reason")


def install_version_guard(target: sessionmaker[Session] | type[Session]) -> None:
    # Marked on the target itself: event.contains() can report a stale registration
    # when a garbage-collected factory's id() is reused, leaving the guard off.
    if getattr(target, "_profectus_version_guard", False):
        return
    event.listen(target, "before_flush", _check_versioned_updates)
    target._profectus_version_guard = True  # type: ignore[union-attr]
