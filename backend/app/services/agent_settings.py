"""Settings → AI agents: which Hermes agent does each role's work, and with which model.

Stored in `app_settings` under "agent_routing" as
`{"<role>": {"agent": "<name>", "model": "tier" | "agent"}}`. A role with no saved
choice uses `profectus-<role>` when the install script created it, else the
default agent.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import Settings
from app.llm.agents import (
    DEFAULT_AGENT,
    ROLE_KEYS,
    ROLES,
    AgentStatus,
    Route,
    agent_keys,
    default_agent_for,
    probe_all,
)
from app.llm.types import Tier
from app.logging import get_logger
from app.models import AppSetting

log = get_logger(__name__)
KEY = "agent_routing"


def _saved(db: Session) -> dict[str, Any]:
    row = db.get(AppSetting, KEY)
    return dict(row.value) if row else {}


def routes(db: Session, settings: Settings) -> dict[str, Route]:
    known = set(agent_keys(settings))
    saved = _saved(db)
    out: dict[str, Route] = {}
    for role in ROLE_KEYS:
        choice = saved.get(role) or {}
        agent = choice.get("agent") or default_agent_for(role, known)
        out[role] = Route(agent=agent, model="agent" if choice.get("model") == "agent" else "tier")
    return out


def routing_reader(
    session_factory: Callable[[], Session], settings: Settings
) -> Callable[[], dict[str, Route]]:
    """For LLMClient: reads the current routing on each call (one small query)."""

    def read() -> dict[str, Route]:
        try:
            with session_factory() as db:
                return routes(db, settings)
        except Exception as e:  # a settings read must never block a learner's request
            log.warning("agent_routing_read_failed", error=f"{e.__class__.__name__}: {e}"[:300])
            return {}

    return read


def role_tiers() -> dict[str, str]:
    """Which tier each role's prompts ask for (strongest wins), for display."""
    from app.llm.prompts import PROMPTS_DIR, load_prompt

    order = [Tier.light, Tier.mid, Tier.strong]
    best: dict[str, Tier] = {}
    for path in PROMPTS_DIR.glob("*/*/v*.toml"):
        p = load_prompt(f"{path.parent.parent.name}/{path.parent.name}")
        if p.role and order.index(p.tier) >= order.index(best.get(p.role, Tier.light)):
            best[p.role] = p.tier
    return {r: t.value for r, t in best.items()}


def view(
    db: Session,
    settings: Settings,
    *,
    prober: Callable[[Settings, dict[str, str]], list[AgentStatus]] | None = None,
) -> dict[str, Any]:
    keys = agent_keys(settings)
    statuses = (prober or (lambda s, k: probe_all(s, k)))(settings, keys)
    current = routes(db, settings)
    saved = _saved(db)
    tiers = role_tiers()
    return {
        "roles": [
            {
                "key": r.key,
                "label": r.label,
                "description": r.description,
                "needs_web": r.needs_web,
                "agent": current[r.key].agent,
                "model": current[r.key].model,
                "chosen": r.key in saved,
                "suggested_agent": default_agent_for(r.key, set(keys)),
                "tier": tiers.get(r.key, "mid"),
                "tier_model": getattr(settings.model_tiers, tiers.get(r.key, "mid")),
            }
            for r in ROLES
        ],
        "agents": [s.as_dict() for s in statuses],
        "hermes_base_url": settings.hermes_base_url,
        "agents_file": str(settings.hermes_agents_file),
        "warnings": warnings(current),
    }


def warnings(current: dict[str, Route]) -> list[str]:
    out = []
    author, examiner = current["author"].agent, current["examiner"].agent
    if author == examiner:
        out.append(
            f"The Author and the Examiner both use {author}. Give the Examiner its own agent "
            "so it never shares memory with the agent that wrote the material."
        )
    return out


def save(
    db: Session, settings: Settings, choices: dict[str, dict[str, str]], actor: str
) -> dict[str, Route]:
    keys = agent_keys(settings)
    clean: dict[str, dict[str, str]] = {}
    for role, choice in choices.items():
        if role not in ROLE_KEYS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown role {role!r}")
        agent = choice.get("agent") or DEFAULT_AGENT
        if agent not in keys:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Profectus has no key for the Hermes agent {agent!r}. "
                "Run deploy/lxc/hermes-agents.sh to register it.",
            )
        model = choice.get("model", "tier")
        if model not in ("tier", "agent"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown model {model!r}")
        clean[role] = {"agent": agent, "model": model}
    row = db.get(AppSetting, KEY)
    if row is None:
        db.add(AppSetting(key=KEY, value=clean, updated_by=actor))
    else:
        row.value = {**row.value, **clean}
        row.updated_by = actor
    db.commit()
    log.info("agent_routing_saved", by=actor, routing=clean)
    return routes(db, settings)
