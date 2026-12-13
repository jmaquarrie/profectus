from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.llm.types import Completion, Message


class LLMProvider(Protocol):
    """Anything that turns messages into a completion. Production: Hermes."""

    name: str

    def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str | None,
        agent: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        """`agent`: the Hermes agent to ask (None = default). `model` None = its own model."""
        ...
