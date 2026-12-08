"""LLM provider that routes every request through Hermes Agent.

Hermes exposes an OpenAI-compatible API server (enable with
API_SERVER_ENABLED=true and API_SERVER_KEY in ~/.hermes/.env, then run
`hermes gateway`). Requests are sent synchronously when the app needs them;
nothing is queued. We pass both `model` and `provider` because Hermes ignores
a bare `model` unless a provider is named.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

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
    ) -> None:
        self.upstream_provider = upstream_provider
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(timeout_s, connect=10.0),
            transport=transport,
        )

    def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        body: dict[str, Any] = {
            "model": model,
            "provider": self.upstream_provider,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
        }
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if temperature is not None:
            body["temperature"] = temperature

        try:
            resp = self._client.post("chat/completions", json=body)
        except httpx.HTTPError as e:
            raise LLMError(f"Hermes request failed: {e.__class__.__name__}: {e}") from e
        if resp.status_code >= 400:
            raise LLMError(f"Hermes returned HTTP {resp.status_code}: {resp.text[:500]}")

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
            model=str(data.get("model") or model),
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            raw=data,
        )

    def close(self) -> None:
        self._client.close()
