"""Engine and session factory. Sync SQLAlchemy: simple, and plenty for one learner."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


@lru_cache
def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Sessions with the versioning guard: Versioned rows change only via helpers."""
    from app.domain.versioning import install_version_guard

    factory = sessionmaker(bind=engine, expire_on_commit=False)
    install_version_guard(factory)
    return factory


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request, committed by the handler."""
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session
