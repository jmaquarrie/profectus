"""Prompt templates stored as versioned files: app/llm/prompts/<name>/v<N>.toml.

Each file holds `description`, `tier`, `role`, `system` and `user` (Jinja2, strict
undefined variables). A new wording is a new file (v2, v3...), so every logged
call records exactly which version produced it. Prompts must stay
subject-agnostic: subject matter arrives only through variables.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, StrictUndefined

from app.llm.types import Message, Tier

PROMPTS_DIR = Path(__file__).parent / "prompts"
_VERSION_RE = re.compile(r"^v(\d+)\.toml$")
_env = Environment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=False)


@dataclass(frozen=True)
class PromptTemplate:
    name: str
    version: str
    tier: Tier
    role: str  # Profectus role whose Hermes agent runs it; "" = the default agent
    description: str
    system: str
    user: str

    def render(self, **variables: Any) -> list[Message]:
        msgs: list[Message] = []
        if self.system.strip():
            msgs.append(Message("system", _env.from_string(self.system).render(**variables)))
        msgs.append(Message("user", _env.from_string(self.user).render(**variables)))
        return msgs


def available_versions(name: str, root: Path = PROMPTS_DIR) -> list[int]:
    folder = root / name
    if not folder.is_dir():
        return []
    found = (_VERSION_RE.match(p.name) for p in folder.iterdir())
    return sorted(int(m.group(1)) for m in found if m)


@lru_cache
def load_prompt(name: str, version: int | None = None, root: Path = PROMPTS_DIR) -> PromptTemplate:
    """Load a prompt by name; latest version unless one is pinned."""
    versions = available_versions(name, root)
    if not versions:
        raise FileNotFoundError(f"No prompt templates for {name!r} in {root}")
    v = versions[-1] if version is None else version
    if v not in versions:
        raise FileNotFoundError(f"Prompt {name!r} has no version {v} (have {versions})")
    data = tomllib.loads((root / name / f"v{v}.toml").read_text(encoding="utf-8"))
    return PromptTemplate(
        name=name,
        version=str(v),
        tier=Tier(data.get("tier", "mid")),
        role=data.get("role", ""),
        description=data.get("description", ""),
        system=data.get("system", ""),
        user=data["user"],
    )
