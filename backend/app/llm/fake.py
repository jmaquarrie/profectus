"""Scripted LLM provider for tests and local UI work without Hermes.

fake = FakeProvider(['{"ok": true, "echo": "x"}'])          # queued replies
fake = FakeProvider(responder=lambda msgs, model: "...")    # computed replies
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from app.llm.types import Completion, LLMError, Message

Responder = Callable[[Sequence[Message], str | None], str]


@dataclass
class FakeCall:
    messages: list[Message]
    model: str | None
    agent: str | None = None


@dataclass
class FakeProvider:
    replies: list[str | Exception] = field(default_factory=list)
    responder: Responder | None = None
    calls: list[FakeCall] = field(default_factory=list)
    name: str = "fake"

    def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str | None,
        agent: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        self.calls.append(FakeCall(list(messages), model, agent))
        if self.replies:
            reply = self.replies.pop(0)
        elif self.responder is not None:
            reply = self.responder(messages, model)
        else:
            raise LLMError("FakeProvider has no scripted reply left")
        if isinstance(reply, Exception):
            raise reply
        return Completion(
            text=reply, model=model or "agent-default", input_tokens=10, output_tokens=10
        )

    def queue(self, *replies: str | Exception) -> None:
        self.replies.extend(replies)
