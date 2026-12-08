from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal


class Tier(StrEnum):
    light = "light"
    mid = "mid"
    strong = "strong"


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)


class LLMError(RuntimeError):
    """The provider could not produce a completion (network, HTTP, malformed reply)."""


class StructuredOutputError(LLMError):
    """The model's reply could not be parsed/validated against the expected schema."""
