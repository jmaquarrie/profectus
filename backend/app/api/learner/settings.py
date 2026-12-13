"""Settings → AI agents: choose the Hermes agent (and model source) for each role."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.auth.deps import CurrentUser, DbSession
from app.services import agent_settings

router = APIRouter(prefix="/settings", tags=["settings"])


class RoleChoice(BaseModel):
    agent: str
    model: Literal["tier", "agent"] = "tier"


@router.get("/agents")
def get_agents(request: Request, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Each role's agent, plus every Hermes agent Profectus has a key for and whether it answers."""
    return agent_settings.view(db, request.app.state.settings)


@router.put("/agents")
def put_agents(
    body: dict[str, RoleChoice], request: Request, user: CurrentUser, db: DbSession
) -> dict[str, Any]:
    settings = request.app.state.settings
    agent_settings.save(
        db, settings, {k: v.model_dump() for k, v in body.items()}, actor=f"user:{user.name}"
    )
    return agent_settings.view(db, settings)
