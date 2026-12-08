from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_ok(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["database"] == "ok"
    assert r.headers["x-request-id"]


def test_health_degraded_when_db_down(settings: Settings) -> None:
    bad = settings.model_copy(
        update={"database_url": "postgresql+psycopg://nobody:x@127.0.0.1:1/none"}
    )
    with TestClient(create_app(bad)) as c:
        r = c.get("/health")
    assert r.status_code == 503
    assert r.json()["database"] == "unavailable"


def test_settings_defaults_match_decisions() -> None:
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.mastery_threshold == 0.85
    assert s.model_tiers.light == "claude-haiku-5-5"
    assert s.model_tiers.mid == "claude-sonnet-5-5"
    assert s.model_tiers.strong == "claude-opus-5-5"
    assert s.hermes_base_url.startswith("http://127.0.0.1:8642")
