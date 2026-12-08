"""Enumerations shared by models and schemas. All subject-agnostic."""

from enum import StrEnum


class SkillType(StrEnum):
    conceptual = "conceptual"
    procedural = "procedural"
    language = "language"
    creative = "creative"
    physical = "physical"
    mixed = "mixed"


class CourseStatus(StrEnum):
    kickoff = "kickoff"
    active = "active"
    paused = "paused"
    completed = "completed"
    archived = "archived"


class KickoffStatus(StrEnum):
    in_progress = "in_progress"
    completed = "completed"
    abandoned = "abandoned"


class SourceKind(StrEnum):
    syllabus = "syllabus"
    textbook = "textbook"
    course = "course"
    other = "other"


class DreyfusLevel(StrEnum):
    novice = "novice"
    beginner = "beginner"
    intermediate = "intermediate"
    advanced = "advanced"
    expert = "expert"


class MilestoneStatus(StrEnum):
    planned = "planned"
    active = "active"
    gate_pending = "gate_pending"
    passed = "passed"


class TopicStatus(StrEnum):
    planned = "planned"
    active = "active"
    mastered = "mastered"
    skipped = "skipped"


class BloomLevel(StrEnum):
    remember = "remember"
    understand = "understand"
    apply = "apply"
    analyse = "analyse"
    evaluate = "evaluate"
    create = "create"


class ClassStatus(StrEnum):
    planned = "planned"
    generating = "generating"
    staged = "staged"
    live = "live"
    completed = "completed"
    skipped = "skipped"


class AssetCategory(StrEnum):
    core = "core"
    assessment = "assessment"
    practice = "practice"
    visual = "visual"
    reading = "reading"
    audio = "audio"
    external = "external"
    real_world = "real_world"
    around = "around"
    invented = "invented"


class AssetStatus(StrEnum):
    draft = "draft"
    staged = "staged"
    live = "live"
    retired = "retired"


class MaterialKind(StrEnum):
    video = "video"
    book = "book"
    article = "article"
    journal = "journal"
    podcast = "podcast"
    courseware = "courseware"
    web_tool = "web_tool"


class MaterialProgressStatus(StrEnum):
    not_started = "not_started"
    started = "started"
    finished = "finished"
    abandoned = "abandoned"


class HomeworkStatus(StrEnum):
    not_started = "not_started"
    in_progress = "in_progress"
    submitted = "submitted"
    marked = "marked"


class GateExamStatus(StrEnum):
    draft = "draft"
    ready = "ready"
    sat = "sat"
    marked = "marked"


class EngagementType(StrEnum):
    session = "session"
    audio = "audio"
    material = "material"
    journal = "journal"
    challenge = "challenge"


class CheckinTrigger(StrEnum):
    weekly = "weekly"
    topic_assessment = "topic_assessment"
    manual = "manual"


class DraftKind(StrEnum):
    asset = "asset"
    class_version = "class_version"
    milestone_plan = "milestone_plan"
    profile_update = "profile_update"
    morning_email = "morning_email"
    gate_exam = "gate_exam"
    exam_marks = "exam_marks"


class DraftStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    promoted = "promoted"


class RunStatus(StrEnum):
    running = "running"
    succeeded = "succeeded"
    failed = "failed"


class LlmCallStatus(StrEnum):
    ok = "ok"
    invalid_output = "invalid_output"
    error = "error"


class DiagnosticStatus(StrEnum):
    in_progress = "in_progress"
    completed = "completed"
