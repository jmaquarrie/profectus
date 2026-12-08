"""LLM plumbing, exercised end-to-end against a fake Hermes (httpx.MockTransport)."""

import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from jinja2 import UndefinedError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ModelPrice, Settings
from app.llm.client import DbCallRecorder, ListRecorder, LLMClient, estimate_cost
from app.llm.hermes import HermesProvider
from app.llm.prompts import PROMPTS_DIR, available_versions, load_prompt
from app.llm.schemas import PingReply
from app.llm.structured import extract_json
from app.llm.types import LLMError, StructuredOutputError, Tier
from app.models.provenance import LlmCall

Handler = Callable[[httpx.Request], httpx.Response]


def hermes_reply(
    content: str, prompt_tokens: int = 40, completion_tokens: int = 12
) -> dict[str, Any]:
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "model": "claude-haiku-5-5",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


class FakeHermes:
    """Scripted replies; records every request body it receives."""

    def __init__(self, *responses: httpx.Response) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0)

    def bodies(self) -> list[dict[str, Any]]:
        return [json.loads(r.content) for r in self.requests]


def make_client(
    settings: Settings, fake: FakeHermes, recorder: Any = None
) -> tuple[LLMClient, Any]:
    recorder = recorder or ListRecorder()
    provider = HermesProvider(
        base_url="http://hermes.test:8642/v1",
        api_key="test-key",
        upstream_provider="anthropic",
        transport=httpx.MockTransport(fake),
    )
    s = settings.model_copy(
        update={"llm_prices": {"claude-haiku-5-5": ModelPrice(input_per_mtok=1, output_per_mtok=5)}}
    )
    return LLMClient(provider, s, recorder), recorder


def test_structured_output_via_fake_transport(settings: Settings) -> None:
    fake = FakeHermes(httpx.Response(200, json=hermes_reply('{"ok": true, "echo": "n-123"}')))
    client, rec = make_client(settings, fake)

    reply = client.structured("system/ping", PingReply, variables={"nonce": "n-123"})

    assert reply == PingReply(ok=True, echo="n-123")
    # The request went to Hermes' OpenAI-compatible endpoint, authenticated,
    # naming both the tier's Claude model and the upstream provider.
    (req,) = fake.requests
    assert req.url == "http://hermes.test:8642/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer test-key"
    body = fake.bodies()[0]
    assert body["model"] == "claude-haiku-5-5"  # system/ping is a light-tier prompt
    assert body["provider"] == "anthropic"
    assert body["stream"] is False
    assert body["messages"][0]["role"] == "system"
    assert "n-123" in body["messages"][-1]["content"]
    assert "JSON Schema" in body["messages"][-1]["content"]
    # Tokens and cost were logged.
    (r,) = rec.records
    assert (r.status, r.input_tokens, r.output_tokens) == ("ok", 40, 12)
    assert r.prompt_name == "system/ping" and r.prompt_version == "1"
    assert r.cost_usd == Decimal("0.000100")  # 40*1/1e6 + 12*5/1e6


def test_tier_override_selects_model(settings: Settings) -> None:
    fake = FakeHermes(httpx.Response(200, json=hermes_reply("hello")))
    client, _ = make_client(settings, fake)
    assert client.text("system/ping", variables={"nonce": "x"}, tier=Tier.strong) == "hello"
    assert fake.bodies()[0]["model"] == "claude-opus-5-5"


def test_invalid_output_is_repaired_once(settings: Settings) -> None:
    fake = FakeHermes(
        httpx.Response(200, json=hermes_reply('{"ok": "maybe"}')),
        httpx.Response(200, json=hermes_reply('```json\n{"ok": true, "echo": "z"}\n```')),
    )
    client, rec = make_client(settings, fake)
    assert client.structured("system/ping", PingReply, variables={"nonce": "z"}).echo == "z"
    second = fake.bodies()[1]["messages"]
    assert second[-2] == {"role": "assistant", "content": '{"ok": "maybe"}'}
    assert "did not validate" in second[-1]["content"]
    assert [r.status for r in rec.records] == ["invalid_output", "ok"]


def test_invalid_output_twice_raises(settings: Settings) -> None:
    fake = FakeHermes(
        httpx.Response(200, json=hermes_reply("not json")),
        httpx.Response(200, json=hermes_reply('{"echo": 3}')),
    )
    client, rec = make_client(settings, fake)
    with pytest.raises(StructuredOutputError):
        client.structured("system/ping", PingReply, variables={"nonce": "z"})
    assert [r.status for r in rec.records] == ["invalid_output", "invalid_output"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="upstream exploded"),
        httpx.Response(200, json={"unexpected": True}),
        httpx.Response(200, text="<html>not json</html>"),
    ],
)
def test_provider_errors_raise_and_are_logged(settings: Settings, response: httpx.Response) -> None:
    client, rec = make_client(settings, FakeHermes(response))
    with pytest.raises(LLMError):
        client.text("system/ping", variables={"nonce": "x"})
    assert rec.records[0].status == "error"
    assert rec.records[0].cost_usd is None


def test_network_failure_raises_llm_error(settings: Settings) -> None:
    def boom(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    provider = HermesProvider(
        base_url="http://hermes.test/v1",
        api_key="k",
        upstream_provider="anthropic",
        transport=httpx.MockTransport(boom),
    )
    with pytest.raises(LLMError, match="ConnectError"):
        LLMClient(provider, settings).text("system/ping", variables={"nonce": "x"})


def test_db_recorder_writes_llm_calls(settings: Settings, db: Session) -> None:
    fake = FakeHermes(httpx.Response(200, json=hermes_reply('{"ok": true, "echo": "d"}')))
    client, _ = make_client(settings, fake, DbCallRecorder(lambda: Session(db.get_bind())))
    client.structured("system/ping", PingReply, variables={"nonce": "d"}, actor="tutor")
    row = db.scalars(select(LlmCall)).one()
    assert (row.prompt_name, row.model, row.provider, row.created_by) == (
        "system/ping",
        "claude-haiku-5-5",
        "hermes",
        "tutor",
    )
    assert (row.input_tokens, row.output_tokens) == (40, 12)


# --- prompts and helpers ---------------------------------------------------------


def test_every_prompt_file_loads() -> None:
    names = sorted(str(p.parent.relative_to(PROMPTS_DIR)) for p in PROMPTS_DIR.rglob("v*.toml"))
    assert names, "expected at least one prompt template"
    for name in set(names):
        tpl = load_prompt(name)
        assert tpl.user.strip() and tpl.description


def test_prompt_versions_and_strict_variables(tmp_path: Path) -> None:
    folder = tmp_path / "demo"
    folder.mkdir()
    (folder / "v1.toml").write_text('tier = "mid"\ndescription = "d"\nuser = "Old {{ x }}"')
    (folder / "v2.toml").write_text('tier = "strong"\ndescription = "d"\nuser = "New {{ x }}"')
    assert available_versions("demo", tmp_path) == [1, 2]
    latest = load_prompt("demo", root=tmp_path)
    assert (latest.version, latest.tier) == ("2", Tier.strong)
    assert latest.render(x="a")[-1].content == "New a"
    assert load_prompt("demo", 1, root=tmp_path).render(x="a")[-1].content == "Old a"
    with pytest.raises(UndefinedError):
        latest.render()
    with pytest.raises(FileNotFoundError):
        load_prompt("demo", 9, root=tmp_path)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"a": 1}', '{"a": 1}'),
        ('```json\n{"a": 1}\n```', '{"a": 1}'),
        ('Sure! {"a": 1} Hope that helps.', '{"a": 1}'),
    ],
)
def test_extract_json(raw: str, expected: str) -> None:
    assert extract_json(raw) == expected


def test_estimate_cost_without_price_is_none() -> None:
    assert estimate_cost({}, "m", 10, 10) is None
    prices = {"m": ModelPrice(input_per_mtok=3, output_per_mtok=15)}
    assert estimate_cost(prices, "m", 1_000_000, 0) == Decimal("3.000000")
    assert estimate_cost(prices, "m", None, 5) is None


def test_db_recorder_failure_does_not_break_the_call(settings: Settings) -> None:
    def broken_factory() -> Session:
        raise RuntimeError("database down")

    fake = FakeHermes(httpx.Response(200, json=hermes_reply('{"ok": true, "echo": "q"}')))
    client, _ = make_client(settings, fake, DbCallRecorder(broken_factory))
    assert client.structured("system/ping", PingReply, variables={"nonce": "q"}).ok
