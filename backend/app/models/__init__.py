"""All models, imported so Base.metadata is complete (Alembic, tests)."""

from app.models.assets import Asset, AssetType, ExternalMaterial, Homework, MaterialProgress
from app.models.auth import AgentToken
from app.models.course import (
    Activity,
    ClassVersion,
    Course,
    CourseClass,
    CurriculumSource,
    Diagnostic,
    KickoffSession,
    Milestone,
    Objective,
    Topic,
    TopicMap,
)
from app.models.engagement import (
    Checkin,
    EngagementEvent,
    JournalEntry,
    OutboundEmail,
    TutorSession,
    WeeklyTarget,
)
from app.models.learner import LearnerProfile, User
from app.models.practice import Attempt, GateExam, Item, Mistake, ReviewCard
from app.models.provenance import (
    AgentRun,
    ChangelogEntry,
    Chunk,
    Document,
    LlmCall,
    ResearchLog,
    StagingDraft,
)
from app.models.settings import AppSetting

__all__ = [
    "Activity",
    "AgentRun",
    "AgentToken",
    "AppSetting",
    "Asset",
    "AssetType",
    "Attempt",
    "ChangelogEntry",
    "Checkin",
    "Chunk",
    "ClassVersion",
    "Course",
    "CourseClass",
    "CurriculumSource",
    "Diagnostic",
    "Document",
    "EngagementEvent",
    "ExternalMaterial",
    "GateExam",
    "Homework",
    "Item",
    "JournalEntry",
    "KickoffSession",
    "LearnerProfile",
    "LlmCall",
    "MaterialProgress",
    "Milestone",
    "Mistake",
    "Objective",
    "OutboundEmail",
    "ResearchLog",
    "ReviewCard",
    "StagingDraft",
    "Topic",
    "TopicMap",
    "TutorSession",
    "User",
    "WeeklyTarget",
]
