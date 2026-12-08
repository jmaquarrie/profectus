"""Helpers to request JSON matching a Pydantic model and to validate the reply."""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, ValidationError

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def schema_instruction(schema: type[BaseModel]) -> str:
    return (
        "Respond with a single JSON object only: no prose, no markdown fences. "
        "It must validate against this JSON Schema:\n"
        + json.dumps(schema.model_json_schema(), separators=(",", ":"))
    )


def extract_json(text: str) -> str:
    """Strip whitespace and an optional ```json fence; fall back to the outermost {...}."""
    s = text.strip()
    m = _FENCE.match(s)
    if m:
        return m.group(1)
    if not s.startswith("{"):
        start, end = s.find("{"), s.rfind("}")
        if start != -1 and end > start:
            return s[start : end + 1]
    return s


def parse_structured[T: BaseModel](text: str, schema: type[T]) -> T:
    """Raises pydantic.ValidationError (incl. for invalid JSON)."""
    return schema.model_validate_json(extract_json(text))


def describe_error(err: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or '<root>'}: {e['msg']}" for e in err.errors()
    )
