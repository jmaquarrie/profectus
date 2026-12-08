"""Structured output for curriculum discovery (researched by Hermes)."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.domain.topic_map import Credibility
from app.models.enums import SourceKind


class SourceTopic(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=500)


class DiscoveredSource(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    url: str | None = None
    kind: SourceKind
    publisher: str | None = None
    credibility: Credibility
    why_chosen: str = Field(min_length=1)
    topics: list[SourceTopic] = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def http_only(cls, v: str | None) -> str | None:
        if v and not v.startswith(("https://", "http://")):
            return None
        return v


class DiscoveryResult(BaseModel):
    sources: list[DiscoveredSource] = Field(min_length=2, max_length=15)
