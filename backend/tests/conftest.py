from __future__ import annotations

from pathlib import Path

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

TEST_DATABASE_URL = os.environ.get(
    "PROFECTUS_TEST_DATABASE_URL",
    "postgresql+psycopg://profectus:profectus@127.0.0.1:5432/profectus_test",
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        database_url=TEST_DATABASE_URL,
        session_secret="test-secret",  # type: ignore[arg-type]
        hermes_agents_file=Path("/nonexistent/hermes-agents.json"),  # tests write their own
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


# --- Database ----------------------------------------------------------------
# The schema is built once per test session by running the real Alembic
# migrations on a freshly reset `public` schema, so every run also proves that
# `alembic upgrade head` works on an empty database. Tables are truncated
# between tests (asset_types keeps its seed rows).

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import Engine, create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import make_session_factory  # noqa: E402

KEEP_TABLES = {"asset_types", "alembic_version"}


def alembic_config(url: str) -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    eng = create_engine(TEST_DATABASE_URL)
    with eng.begin() as conn:
        # Drop every table in public (leaving the pgvector extension in place).
        # Works whether the test role is a plain owner (dev, setup-postgres.sh)
        # or the bootstrap superuser (CI's Postgres image).
        conn.execute(
            text(
                """
                DO $$ DECLARE r record; BEGIN
                  FOR r IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
                    EXECUTE format('DROP TABLE IF EXISTS public.%I CASCADE', r.tablename);
                  END LOOP;
                END $$;
                """
            )
        )
    command.upgrade(alembic_config(TEST_DATABASE_URL), "head")
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with make_session_factory(engine)() as session:  # includes the versioning guard
        yield session
    tables = [t for t in Base.metadata.tables if t not in KEEP_TABLES]
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db_client(engine: Engine, settings: Settings) -> Iterator[TestClient]:
    """App client against the migrated test database."""
    with TestClient(create_app(settings)) as c:
        yield c
    tables = [t for t in Base.metadata.tables if t not in KEEP_TABLES]
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


# --- LLM ------------------------------------------------------------------------

from app.llm.client import ListRecorder, LLMClient  # noqa: E402
from app.llm.fake import FakeProvider  # noqa: E402


@pytest.fixture
def fake_llm() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def app_client(engine: Engine, settings: Settings, fake_llm: FakeProvider) -> Iterator[TestClient]:
    """App against the migrated test DB, with the LLM replaced by `fake_llm`."""
    llm = LLMClient(fake_llm, settings, ListRecorder())
    with TestClient(create_app(settings, llm=llm)) as c:
        yield c
    tables = [t for t in Base.metadata.tables if t not in KEEP_TABLES]
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


@pytest.fixture
def learner(app_client: TestClient, db: Session) -> TestClient:
    """`app_client`, signed in as a freshly created learner."""
    from app.auth.service import upsert_user

    upsert_user(db, email="learner@example.org", name="Learner", password="a long password")
    r = app_client.post(
        "/api/auth/login", json={"email": "learner@example.org", "password": "a long password"}
    )
    assert r.status_code == 200
    return app_client
