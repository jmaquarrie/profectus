"""LLM provider that routes every request through Hermes Agent.

Hermes exposes an OpenAI-compatible API server (enable with
API_SERVER_ENABLED=true and API_SERVER_KEY in ~/.hermes/.env, then run
`hermes gateway`). Requests are sent synchronously when the app needs them;
nothing is queued. We pass both `model` and `provider` because Hermes ignores
a bare `model` unless a provider is named; with no model, the agent uses its own.

Each request goes to one Hermes agent: the default agent at `/v1/...`, a named
agent at `/p/<name>/v1/...` with that agent's own key (see app/llm/agents.py).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import httpx

from app.llm.agents import DEFAULT_AGENT, agent_base_url
from app.llm.types import Completion, LLMError, Message


class HermesProvider:
    name = "hermes"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        upstream_provider: str,
        timeout_s: float = 180.0,
        transport: httpx.BaseTransport | None = None,
        agent_keys: Callable[[], dict[str, str]] | None = None,
    ) -> None:
        self.upstream_provider = upstream_provider
        self.base_url = base_url
        self._default_key = api_key
        # Read on every request, so agents added by the install script work without a restart.
        self._agent_keys = agent_keys or (lambda: {})
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout_s, connect=10.0),
            transport=transport,
        )

    def _target(self, agent: str | None) -> tuple[str, str]:
        name = agent or DEFAULT_AGENT
        if name == DEFAULT_AGENT:
            return agent_base_url(self.base_url, name), self._default_key
        key = self._agent_keys().get(name)
        if not key:
            raise LLMError(
                f"No key for Hermes agent {name!r}. Run deploy/lxc/hermes-agents.sh, "
                "or choose another agent in Settings."
            )
        return agent_base_url(self.base_url, name), key

    def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str | None,
        agent: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        url, key = self._target(agent)
        body: dict[str, Any] = {
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
        }
        if model is not None:
            body["model"] = model
            body["provider"] = self.upstream_provider
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if temperature is not None:
            body["temperature"] = temperature

        try:
            resp = self._client.post(
                f"{url}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {key}"},
            )
        except httpx.HTTPError as e:
            raise LLMError(
                f"Hermes request failed (agent {agent or DEFAULT_AGENT}): "
                f"{e.__class__.__name__}: {e}"
            ) from e
        if resp.status_code >= 400:
            raise LLMError(
                f"Hermes agent {agent or DEFAULT_AGENT} returned HTTP {resp.status_code}: "
                f"{resp.text[:500]}"
            )

        try:
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise LLMError(f"Unexpected Hermes response shape: {resp.text[:500]}") from e
        if not isinstance(text, str):
            raise LLMError("Hermes response content was not text")

        usage = data.get("usage") or {}
        return Completion(
            text=text,
            model=str(data.get("model") or model or agent or DEFAULT_AGENT),
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            raw=data,
        )

    def close(self) -> None:
        self._client.close()
