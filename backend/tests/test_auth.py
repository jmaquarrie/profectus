import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, verify_password
from app.auth.scopes import ROLE_SCOPES, AgentRole, Scope, has_scope, parse_scopes, scopes_for
from app.auth.service import issue_agent_token, revoke_agent_token, upsert_user
from app.auth.tokens import TOKEN_PREFIX, generate_token, hash_token
from app.models.auth import AgentToken

# --- passwords ---------------------------------------------------------------


def test_password_round_trip() -> None:
    h = hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "correct horse battery")
    assert not verify_password(h, "wrong password!!")
    assert not verify_password(None, "anything at all")
    assert not verify_password("not-a-hash", "anything at all")


def test_short_password_rejected() -> None:
    with pytest.raises(ValueError):
        hash_password("short")


# --- tokens and scopes (pure) ---------------------------------------------------


def test_tokens_are_random_and_hashed() -> None:
    a, b = generate_token(), generate_token()
    assert a != b and a.startswith(TOKEN_PREFIX)
    assert len(hash_token(a)) == 64 and hash_token(a) == hash_token(a)
    assert hash_token(a) != hash_token(b)


def test_every_role_has_default_scopes() -> None:
    assert set(ROLE_SCOPES) == set(AgentRole)
    assert all(ROLE_SCOPES[r] for r in AgentRole)


def test_separation_of_duties_in_default_scopes() -> None:
    # The Examiner works from objectives only: no drafts, no teaching context.
    examiner = ROLE_SCOPES[AgentRole.examiner]
    assert examiner == {Scope.exams_write}
    # The Author writes material but cannot audit or set exams.
    author = ROLE_SCOPES[AgentRole.author]
    assert Scope.drafts_audit not in author and Scope.exams_write not in author
    # The Auditor checks drafts but cannot write them.
    assert Scope.drafts_write not in ROLE_SCOPES[AgentRole.auditor]
    # Only the Analyst may propose profile changes.
    proposers = [r for r, s in ROLE_SCOPES.items() if Scope.profile_propose in s]
    assert proposers == [AgentRole.analyst]
    # Only the Scout logs research (it is the only agent that searches).
    researchers = [r for r, s in ROLE_SCOPES.items() if Scope.research_write in s]
    assert researchers == [AgentRole.scout]


def test_scopes_for_allows_subset_only() -> None:
    assert scopes_for(AgentRole.scout) == ROLE_SCOPES[AgentRole.scout]
    assert scopes_for(AgentRole.scout, ["context:read"]) == {Scope.context_read}
    with pytest.raises(ValueError, match="not permitted"):
        scopes_for(AgentRole.scout, ["drafts:write"])
    with pytest.raises(ValueError, match="Unknown scope"):
        parse_scopes(["admin:*"])


def test_has_scope() -> None:
    assert has_scope(["drafts:read", "drafts:audit"], Scope.drafts_audit)
    assert not has_scope(["drafts:read"], Scope.drafts_audit)
    assert not has_scope([], Scope.drafts_read)


# --- persistence ---------------------------------------------------------------


def test_issued_token_stores_only_hash(db: Session) -> None:
    row, plaintext = issue_agent_token(db, role=AgentRole.auditor)
    stored = db.get(AgentToken, row.id)
    assert stored is not None
    assert stored.token_hash == hash_token(plaintext)
    assert plaintext not in stored.token_hash
    assert sorted(stored.scopes) == ["drafts:audit", "drafts:read"]
    assert revoke_agent_token(db, str(row.id))
    assert not revoke_agent_token(db, str(row.id))


# --- session login --------------------------------------------------------------


def test_login_flow(db_client: TestClient, db: Session) -> None:
    upsert_user(db, email="Learner@Example.org", name="Learner", password="a long password")

    assert db_client.get("/api/auth/me").status_code == 401

    bad = db_client.post(
        "/api/auth/login", json={"email": "learner@example.org", "password": "nope nope nope"}
    )
    assert bad.status_code == 401

    ok = db_client.post(
        "/api/auth/login", json={"email": "learner@example.org", "password": "a long password"}
    )
    assert ok.status_code == 200
    assert "profectus_session" in ok.cookies
    assert db_client.get("/api/auth/me").json()["email"] == "learner@example.org"

    assert db_client.post("/api/auth/logout").status_code == 204
    assert db_client.get("/api/auth/me").status_code == 401
