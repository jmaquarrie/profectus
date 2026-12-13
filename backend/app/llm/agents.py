"""Which Hermes agent does each Profectus role's work.

Hermes runs several independent agents (it used to call them profiles), each with
its own memory, tools and API key, served by one gateway: the default agent at
`/v1/...` and a named agent at `/p/<name>/v1/...`. Profectus sends each request
to the agent chosen for its role, so the Author and the Examiner never share an
agent's memory, and only the roles that need the web get web tools.

`deploy/lxc/hermes-agents.sh` creates one agent per role (`profectus-<role>`)
and writes every agent's key to the agents file, which the app reads on each
request. The choice per role is made on the Settings page.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx

from app.config import Settings

DEFAULT_AGENT = "default"
AGENT_PREFIX = "profectus-"
ModelSource = Literal["tier", "agent"]


@dataclass(frozen=True)
class Role:
    key: str
    label: str
    description: str
    needs_web: bool = False


ROLES: tuple[Role, ...] = (
    Role("guide", "Kickoff guide", "Talks you through a new course and captures your goals."),
    Role("scout", "Scout", "Researches curricula and sources on the web.", needs_web=True),
    Role("architect", "Architect", "Plans each milestone: topics, objectives and classes."),
    Role(
        "author",
        "Author",
        "Reads sources and writes each class's material and practice.",
        needs_web=True,
    ),
    Role(
        "examiner",
        "Examiner",
        "Writes placement tests, class checks and gate exams from the objectives only, "
        "and marks written work against rubrics.",
    ),
    Role("tutor", "Tutor", "Answers questions and plays the newcomer in teach-back."),
    Role("coach", "Coach", "Writes the note in your morning email."),
)
ROLE_KEYS = frozenset(r.key for r in ROLES)


@dataclass(frozen=True)
class Route:
    agent: str = DEFAULT_AGENT
    model: ModelSource = "tier"  # tier: Profectus names the model; agent: the agent's own


def default_agent_for(role: str, known: set[str]) -> str:
    name = AGENT_PREFIX + role
    return name if name in known else DEFAULT_AGENT


# --- Agent keys -------------------------------------------------------------------------


def read_agents_file(path: Path) -> dict[str, str]:
    """`{"agents": {"<name>": "<API_SERVER_KEY>"}}`; a missing or broken file means none."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    agents = data.get("agents") if isinstance(data, dict) else None
    if not isinstance(agents, dict):
        return {}
    return {str(k): str(v) for k, v in agents.items() if k and v and k != DEFAULT_AGENT}


def agent_keys(settings: Settings) -> dict[str, str]:
    """Every agent Profectus can call, with its key. The default agent always comes first."""
    keys = {DEFAULT_AGENT: settings.hermes_api_key.get_secret_value()}
    keys.update(read_agents_file(settings.hermes_agents_file))
    return keys


def agent_base_url(base_url: str, agent: str) -> str:
    """`http://host:8642/v1` → `http://host:8642/p/<agent>/v1` for a named agent."""
    base = base_url.rstrip("/")
    if agent == DEFAULT_AGENT:
        return base
    root = base[: -len("/v1")] if base.endswith("/v1") else base
    return f"{root}/p/{agent}/v1"


# --- Probing ----------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentStatus:
    name: str
    status: Literal["online", "unauthorised", "offline", "error"]
    model: str | None = None
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "model": self.model,
            "detail": self.detail,
        }


def probe(
    settings: Settings,
    name: str,
    key: str,
    *,
    transport: httpx.BaseTransport | None = None,
    timeout_s: float = 4.0,
) -> AgentStatus:
    """Ask the agent's `/v1/models` (cheap: no model call) whether it answers."""
    url = agent_base_url(settings.hermes_base_url, name) + "/models"
    try:
        with httpx.Client(timeout=timeout_s, transport=transport) as client:
            r = client.get(url, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as e:
        return AgentStatus(name, "offline", detail=f"{e.__class__.__name__}: {e}"[:200])
    if r.status_code in (401, 403):
        return AgentStatus(name, "unauthorised", detail="Hermes rejected the key")
    if r.status_code == 404:
        return AgentStatus(
            name,
            "error",
            detail="Hermes isn't serving this agent (HTTP 404). Check `hermes gateway status`; "
            "your Hermes may need updating for multi-agent routing",
        )
    if r.status_code >= 400:
        return AgentStatus(name, "error", detail=f"HTTP {r.status_code}")
    try:
        model = r.json()["data"][0]["id"]
    except (ValueError, KeyError, IndexError, TypeError):
        model = None
    return AgentStatus(name, "online", model=model)


def probe_all(
    settings: Settings,
    keys: dict[str, str],
    *,
    prober: Callable[[Settings, str, str], AgentStatus] = probe,
) -> list[AgentStatus]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(lambda kv: prober(settings, kv[0], kv[1]), keys.items()))
