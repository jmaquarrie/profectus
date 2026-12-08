"""FastAPI dependencies: learner session and scoped agent tokens."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.scopes import Scope, has_scope
from app.auth.tokens import hash_token
from app.db.session import get_db
from app.models.auth import AgentToken
from app.models.learner import User

SESSION_USER_KEY = "user_id"

DbSession = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: DbSession) -> User:
    raw = request.session.get(SESSION_USER_KEY)
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    user = db.get(User, uuid.UUID(raw))
    if user is None or not user.is_active:
        request.session.clear()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


@dataclass(frozen=True)
class AgentPrincipal:
    token_id: uuid.UUID
    agent: str
    scopes: frozenset[str]


_bearer = HTTPBearer(auto_error=False)


def current_agent(
    db: DbSession,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AgentPrincipal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Missing agent token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = db.scalar(
        select(AgentToken).where(
            AgentToken.token_hash == hash_token(creds.credentials),
            AgentToken.revoked_at.is_(None),
        )
    )
    if token is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or revoked agent token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token.last_used_at = datetime.now(UTC)
    db.commit()
    return AgentPrincipal(token.id, token.agent, frozenset(token.scopes))


def require_scope(scope: Scope) -> Callable[..., AgentPrincipal]:
    """Dependency factory: the calling agent's token must carry `scope`."""

    def dependency(
        agent: Annotated[AgentPrincipal, Depends(current_agent)],
    ) -> AgentPrincipal:
        if not has_scope(agent.scopes, scope):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"Token for {agent.agent!r} lacks scope {scope.value}"
            )
        return agent

    dependency.__name__ = f"require_{scope.name}"
    return dependency
