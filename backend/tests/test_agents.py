"""Each role's requests go to the Hermes agent chosen for it in Settings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.config import Settings
from app.llm.agents import (
    AgentStatus,
    Route,
    agent_base_url,
    agent_keys,
    probe,
    read_agents_file,
)
from app.llm.client import ListRecorder, LLMClient
from app.llm.fake import FakeProvider
from app.llm.hermes import HermesProvider
from app.llm.schemas import PingReply
from app.llm.types import LLMError
from app.services import agent_settings


def write_agents(path: Path, **agents: str) -> Path:
    path.write_text(json.dumps({"agents": agents}), encoding="utf-8")
    return path


def reply(text: str) -> dict[str, Any]:
    return {"choices": [{"message": {"content": text}}], "usage": {}}


def test_agent_base_url() -> None:
    assert agent_base_url("http://h:8642/v1", "default") == "http://h:8642/v1"
    assert agent_base_url("http://h:8642/v1/", "profectus-author") == (
        "http://h:8642/p/profectus-author/v1"
    )


def test_agents_file(tmp_path: Path, settings: Settings) -> None:
    assert read_agents_file(tmp_path / "missing.json") == {}
    (tmp_path / "bad.json").write_text("{not json")
    assert read_agents_file(tmp_path / "bad.json") == {}
    f = write_agents(tmp_path / "a.json", **{"profectus-author": "k1", "default": "x", "": "y"})
    assert read_agents_file(f) == {"profectus-author": "k1"}
    s = settings.model_copy(update={"hermes_agents_file": f, "hermes_api_key": SecretStr("dk")})
    assert agent_keys(s) == {"default": "dk", "profectus-author": "k1"}


def test_provider_sends_to_the_named_agent_with_its_key() -> None:
    seen: list[httpx.Request] = []

    def handler(r: httpx.Request) -> httpx.Response:
        seen.append(r)
        return httpx.Response(200, json=reply("hi"))

    p = HermesProvider(
        base_url="http://h:8642/v1",
        api_key="default-key",
        upstream_provider="anthropic",
        transport=httpx.MockTransport(handler),
        agent_keys=lambda: {"profectus-tutor": "tutor-key"},
    )
    p.complete([], model="m1", agent="profectus-tutor")
    p.complete([], model=None, agent=None)
    assert str(seen[0].url) == "http://h:8642/p/profectus-tutor/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer tutor-key"
    assert json.loads(seen[0].content)["model"] == "m1"
    assert str(seen[1].url) == "http://h:8642/v1/chat/completions"
    assert seen[1].headers["authorization"] == "Bearer default-key"
    body = json.loads(seen[1].content)
    assert "model" not in body and "provider" not in body  # the agent's own model
    with pytest.raises(LLMError, match="No key for Hermes agent 'nobody'"):
        p.complete([], model="m1", agent="nobody")
    assert len(seen) == 2  # nothing sent without a key


def test_client_routes_by_prompt_role(settings: Settings) -> None:
    fake = FakeProvider()
    rec = ListRecorder()
    routing = {"coach": Route("profectus-coach", "tier"), "tutor": Route("my-own", "agent")}
    client = LLMClient(fake, settings, rec, routing=routing.copy)

    # coach/morning is tagged role = "coach": its agent, with the light tier's model.
    fake.queue("A note.")
    client.text("coach/morning", variables={"facts": [], "motivation": "gentle"})
    assert (fake.calls[-1].agent, fake.calls[-1].model) == ("profectus-coach", "claude-haiku-5-5")
    assert rec.records[-1].agent == "profectus-coach"

    # A role set to use the agent's own model sends none.
    fake.queue('{"ok": true, "echo": "n"}')
    client.structured("system/ping", PingReply, variables={"nonce": "n"}, role="tutor")
    assert (fake.calls[-1].agent, fake.calls[-1].model) == ("my-own", None)
    assert rec.records[-1].model == "agent-default"  # what the agent reported serving

    # No role (and no override): the default agent with the tier model.
    fake.queue('{"ok": true, "echo": "n"}')
    client.structured("system/ping", PingReply, variables={"nonce": "n"})
    assert (fake.calls[-1].agent, fake.calls[-1].model) == ("default", "claude-haiku-5-5")


def test_every_prompt_names_a_known_role() -> None:
    from app.llm.agents import ROLE_KEYS
    from app.llm.prompts import PROMPTS_DIR, load_prompt

    for path in PROMPTS_DIR.glob("*/*/v*.toml"):
        p = load_prompt(f"{path.parent.parent.name}/{path.parent.name}")
        assert p.role in ROLE_KEYS or p.name == "system/ping", p.name


def test_probe(settings: Settings) -> None:
    def online(r: httpx.Request) -> httpx.Response:
        assert r.url.path == "/p/a/v1/models"
        return httpx.Response(200, json={"data": [{"id": "a"}]})

    assert probe(settings, "a", "k", transport=httpx.MockTransport(online)) == AgentStatus(
        "a", "online", model="a"
    )
    denied = httpx.MockTransport(lambda r: httpx.Response(401))
    assert probe(settings, "a", "k", transport=denied).status == "unauthorised"

    def down(r: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    assert probe(settings, "a", "k", transport=httpx.MockTransport(down)).status == "offline"


@pytest.fixture
def agents_file(tmp_path: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Path:
    f = write_agents(
        tmp_path / "agents.json",
        **{"profectus-author": "k1", "profectus-examiner": "k2", "my-agent": "k3"},
    )
    monkeypatch.setattr(settings, "hermes_agents_file", f)
    monkeypatch.setattr(
        agent_settings,
        "probe_all",
        lambda s, keys: [AgentStatus(n, "online", model=n) for n in keys],
    )
    return f


def test_settings_defaults_choice_and_validation(
    learner: TestClient, agents_file: Path, settings: Settings, db: Session
) -> None:
    body = learner.get("/api/settings/agents").json()
    by_role = {r["key"]: r for r in body["roles"]}
    assert len(by_role) == 7
    # Agents the install script created are used by default; others fall back to default.
    assert by_role["author"]["agent"] == "profectus-author"
    assert by_role["examiner"]["agent"] == "profectus-examiner"
    assert by_role["tutor"]["agent"] == "default"
    assert by_role["author"]["needs_web"] and not by_role["examiner"]["needs_web"]
    assert by_role["examiner"]["tier_model"] == "claude-opus-5-5"
    assert [a["name"] for a in body["agents"]] == [
        "default", "profectus-author", "profectus-examiner", "my-agent"
    ]  # fmt: skip
    assert body["warnings"] == []

    r = learner.put(
        "/api/settings/agents",
        json={
            "tutor": {"agent": "my-agent", "model": "agent"},
            "examiner": {"agent": "profectus-author"},
        },
    )
    assert r.status_code == 200
    by_role = {x["key"]: x for x in r.json()["roles"]}
    assert (by_role["tutor"]["agent"], by_role["tutor"]["model"]) == ("my-agent", "agent")
    assert "Author and the Examiner both use profectus-author" in r.json()["warnings"][0]
    routes = agent_settings.routes(db, settings)
    assert routes["tutor"] == Route("my-agent", "agent")

    assert (
        learner.put("/api/settings/agents", json={"tutor": {"agent": "ghost"}}).status_code == 422
    )
    assert (
        learner.put("/api/settings/agents", json={"nobody": {"agent": "default"}}).status_code
        == 422
    )


def test_settings_need_sign_in(app_client: TestClient) -> None:
    assert app_client.get("/api/settings/agents").status_code == 401
