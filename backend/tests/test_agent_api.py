"""Agent-token scoping: each endpoint admits exactly the roles whose scopes allow it."""

import uuid
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.agent import router
from app.auth.scopes import ROLE_SCOPES, AgentRole, Scope
from app.auth.service import issue_agent_token, revoke_agent_token
from app.models.auth import AgentToken

CID = str(uuid.uuid4())
DID = str(uuid.uuid4())

# (method, path, required scope)
ENDPOINTS = [
    ("GET", f"/agent/context/next-classes?course_id={CID}", Scope.context_read),
    ("POST", "/agent/research-log", Scope.research_write),
    ("POST", "/agent/drafts", Scope.drafts_write),
    ("GET", "/agent/drafts?status=pending", Scope.drafts_read),
    ("POST", f"/agent/drafts/{DID}/audit", Scope.drafts_audit),
    ("POST", "/agent/profile-updates", Scope.profile_propose),
    ("GET", f"/agent/progress-summary?course_id={CID}", Scope.progress_read),
    ("POST", "/agent/milestone-plan", Scope.milestone_propose),
    ("POST", "/agent/emails/morning", Scope.email_submit),
    ("POST", "/agent/exams", Scope.exams_write),
    ("POST", f"/agent/exams/{DID}/marks", Scope.exams_write),
]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def tokens(db: Session) -> dict[AgentRole, str]:
    return {role: issue_agent_token(db, role=role)[1] for role in AgentRole}


def _scope_checks(dependant: Any) -> list[str]:
    found = []
    for dep in dependant.dependencies:
        name = getattr(dep.call, "__name__", "")
        if name.startswith("require_"):
            found.append(name)
        found.extend(_scope_checks(dep))
    return found


def test_every_agent_route_is_covered_and_scoped() -> None:
    routes = [r for r in router.routes if isinstance(r, APIRoute) and r.path != "/agent/whoami"]
    tested = {(m, p.split("?")[0]) for m, p, _ in ENDPOINTS}
    for r in routes:
        assert _scope_checks(r.dependant), f"{r.path} has no scope check"
        for method in r.methods:
            concrete = r.path.replace("{draft_id}", DID).replace("{exam_id}", DID)
            assert (method, concrete) in tested, f"untested route {method} {r.path}"


def test_scoped_token_reaches_stub_and_unscoped_is_refused(
    db_client: TestClient, tokens: dict[AgentRole, str]
) -> None:
    """The acceptance criterion, spelled out for the Scout."""
    ok = db_client.get(
        f"/agent/context/next-classes?course_id={CID}", headers=bearer(tokens[AgentRole.scout])
    )
    assert ok.status_code == 501
    assert ok.json()["detail"]["endpoint"] == "GET /agent/context/next-classes"

    refused = db_client.post("/agent/drafts", headers=bearer(tokens[AgentRole.scout]))
    assert refused.status_code == 403
    assert "lacks scope drafts:write" in refused.json()["detail"]


@pytest.mark.parametrize(("method", "path", "scope"), ENDPOINTS)
def test_scope_matrix(
    db_client: TestClient, tokens: dict[AgentRole, str], method: str, path: str, scope: Scope
) -> None:
    for role, token in tokens.items():
        r = db_client.request(method, path, headers=bearer(token))
        # Scoped roles get past auth: 501 for stubs, 422 for real endpoints sent no body.
        expected = {501, 422} if scope in ROLE_SCOPES[role] else {403}
        assert r.status_code in expected, f"{role.value} {method} {path}: {r.status_code}"


def test_examiner_cannot_see_drafts_or_teaching_context(
    db_client: TestClient, tokens: dict[AgentRole, str]
) -> None:
    h = bearer(tokens[AgentRole.examiner])
    assert db_client.get("/agent/drafts", headers=h).status_code == 403
    assert (
        db_client.get(f"/agent/context/next-classes?course_id={CID}", headers=h).status_code == 403
    )


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer pfx_not-a-real-token"}, {"Authorization": "Basic abc"}],
)
def test_missing_or_bad_token_is_401(db_client: TestClient, headers: dict[str, str]) -> None:
    r = db_client.post("/agent/drafts", headers=headers)
    assert r.status_code == 401


def test_revoked_token_is_401(db_client: TestClient, db: Session) -> None:
    row, token = issue_agent_token(db, role=AgentRole.author)
    assert db_client.post("/agent/drafts", headers=bearer(token)).status_code == 501
    revoke_agent_token(db, str(row.id))
    assert db_client.post("/agent/drafts", headers=bearer(token)).status_code == 401


def test_narrowed_token(db_client: TestClient, db: Session) -> None:
    _, token = issue_agent_token(db, role=AgentRole.auditor, scopes=["drafts:read"])
    assert db_client.get("/agent/drafts", headers=bearer(token)).status_code == 501
    assert db_client.post(f"/agent/drafts/{DID}/audit", headers=bearer(token)).status_code == 403


def test_whoami_and_last_used(db_client: TestClient, db: Session) -> None:
    row, token = issue_agent_token(db, role=AgentRole.coach)
    r = db_client.get("/agent/whoami", headers=bearer(token))
    assert r.json() == {"agent": "coach", "scopes": ["email:submit", "progress:read"]}
    db.expire_all()
    stored = db.get(AgentToken, row.id)
    assert stored is not None and stored.last_used_at is not None


def test_session_cookie_does_not_grant_agent_access(db_client: TestClient) -> None:
    """The learner's web session and agent tokens are separate auth systems."""
    db_client.cookies.set("profectus_session", "anything")
    assert db_client.get("/agent/whoami").status_code == 401
