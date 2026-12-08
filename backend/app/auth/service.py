"""Account and token administration, used by the CLI and tests."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.auth.scopes import AgentRole, scopes_for
from app.auth.tokens import generate_token, hash_token
from app.models.auth import AgentToken
from app.models.learner import LearnerProfile, User


def upsert_user(db: Session, *, email: str, name: str, password: str) -> User:
    """Create the learner (or reset their password). Single user to start."""
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, name=name)
        db.add(user)
        db.flush()
        db.add(LearnerProfile(user_id=user.id))
    user.name = name
    user.password_hash = hash_password(password)
    db.commit()
    return user


def issue_agent_token(
    db: Session, *, role: AgentRole, scopes: Iterable[str] | None = None, label: str | None = None
) -> tuple[AgentToken, str]:
    """Create a token; returns the row and the plaintext (shown once, never stored)."""
    granted = scopes_for(role, scopes)
    plaintext = generate_token()
    row = AgentToken(
        agent=role.value,
        label=label,
        token_hash=hash_token(plaintext),
        scopes=sorted(s.value for s in granted),
    )
    db.add(row)
    db.commit()
    return row, plaintext


def revoke_agent_token(db: Session, token_id: str) -> bool:
    row = db.get(AgentToken, token_id)
    if row is None or row.revoked_at is not None:
        return False
    row.revoked_at = datetime.now(UTC)
    db.commit()
    return True
