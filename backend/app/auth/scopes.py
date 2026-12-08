"""Agent API scopes and the default scope set for each agent role.

Separation of duties is enforced here: e.g. the Examiner gets no scope that
exposes teaching material or drafts, and only the Analyst may propose profile
changes. Tokens can be issued with a narrower set, never a broader one.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class Scope(StrEnum):
    context_read = "context:read"
    research_write = "research:write"
    drafts_write = "drafts:write"
    drafts_read = "drafts:read"
    drafts_audit = "drafts:audit"
    profile_propose = "profile:propose"
    progress_read = "progress:read"
    milestone_propose = "milestone:propose"
    email_submit = "email:submit"
    exams_write = "exams:write"


class AgentRole(StrEnum):
    architect = "architect"
    scout = "scout"
    author = "author"
    auditor = "auditor"
    examiner = "examiner"
    analyst = "analyst"
    coach = "coach"


ROLE_SCOPES: dict[AgentRole, frozenset[Scope]] = {
    AgentRole.scout: frozenset({Scope.context_read, Scope.research_write}),
    AgentRole.author: frozenset({Scope.context_read, Scope.drafts_write}),
    AgentRole.auditor: frozenset({Scope.drafts_read, Scope.drafts_audit}),
    AgentRole.analyst: frozenset({Scope.progress_read, Scope.profile_propose}),
    AgentRole.coach: frozenset({Scope.progress_read, Scope.email_submit}),
    AgentRole.architect: frozenset({Scope.progress_read, Scope.milestone_propose}),
    AgentRole.examiner: frozenset({Scope.exams_write}),
}


def parse_scopes(values: Iterable[str]) -> frozenset[Scope]:
    """Validate scope strings; raises ValueError on an unknown scope."""
    out: set[Scope] = set()
    for v in values:
        v = v.strip()
        if not v:
            continue
        try:
            out.add(Scope(v))
        except ValueError:
            raise ValueError(f"Unknown scope: {v!r}") from None
    return frozenset(out)


def scopes_for(role: AgentRole, requested: Iterable[str] | None = None) -> frozenset[Scope]:
    """Scopes for a new token: the role default, or a subset of it if requested."""
    allowed = ROLE_SCOPES[role]
    if requested is None:
        return allowed
    wanted = parse_scopes(requested)
    extra = wanted - allowed
    if extra:
        names = ", ".join(sorted(extra))
        raise ValueError(f"Scopes not permitted for {role.value}: {names}")
    return wanted


def has_scope(granted: Iterable[str], required: Scope) -> bool:
    return required.value in set(granted)
