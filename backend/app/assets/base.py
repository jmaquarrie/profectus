"""Generator and validator interfaces for learning assets.

A generator builds an asset payload for a class/objective (Phase 6 fills these
in; until then every type has a stub). A validator checks a payload before it
may be staged or promoted. Generators never compute learner-facing numbers
with the LLM: types flagged generated_by_code must use code templates.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class GenerationContext:
    course_id: uuid.UUID
    topic_id: uuid.UUID | None = None
    objective_ids: tuple[uuid.UUID, ...] = ()
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidationResult:
    errors: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.errors


class AssetGenerator(Protocol):
    def generate(self, ctx: GenerationContext) -> dict[str, Any]: ...


class AssetValidator(Protocol):
    def validate(self, payload: Any) -> ValidationResult: ...


class GeneratorNotImplemented(NotImplementedError):
    pass


class StubGenerator:
    """Placeholder until the type's real generator exists."""

    def __init__(self, key: str) -> None:
        self.key = key

    def generate(self, ctx: GenerationContext) -> dict[str, Any]:
        raise GeneratorNotImplemented(f"No generator for asset type {self.key!r} yet")


class BasicValidator:
    """Structural checks shared by every type until it gets its own validator."""

    def __init__(self, *, requires_citations: bool = False) -> None:
        self.requires_citations = requires_citations

    def validate(self, payload: Any) -> ValidationResult:
        errors: list[str] = []
        if not isinstance(payload, dict):
            return ValidationResult(("payload must be a JSON object",))
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append("payload.title is required")
        if self.requires_citations:
            cites = payload.get("citations")
            if not isinstance(cites, list) or not cites:
                errors.append("this asset type requires at least one citation")
            elif not all(isinstance(c, dict) and (c.get("url") or c.get("title")) for c in cites):
                errors.append("each citation needs a url or title")
        return ValidationResult(tuple(errors))
