"""Pydantic models for structured LLM outputs, one per prompt that returns JSON."""

from __future__ import annotations

from pydantic import BaseModel


class PingReply(BaseModel):
    ok: bool
    echo: str
