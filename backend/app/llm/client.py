"""LLMClient: template → provider (Hermes) → validated output, with call logging.

    client = build_llm_client(settings, recorder=DbCallRecorder(session_factory))
    result = client.structured("system/ping", PingReply, variables={"nonce": "abc"})

Numbers shown to the learner must never come from here: the LLM writes words,
code computes figures.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.config import ModelPrice, Settings
from app.llm.agents import Route, agent_keys
from app.llm.hermes import HermesProvider
from app.llm.prompts import PromptTemplate, load_prompt
from app.llm.provider import LLMProvider
from app.llm.structured import describe_error, parse_structured, schema_instruction
from app.llm.types import Completion, LLMError, Message, StructuredOutputError, Tier
from app.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class CallRecord:
    prompt_name: str
    prompt_version: str
    tier: str
    model: str
    provider: str
    agent: str
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: Decimal | None
    latency_ms: int
    status: str  # ok | invalid_output | error
    error: str | None
    created_by: str
    course_id: uuid.UUID | None


class CallRecorder(Protocol):
    def record(self, rec: CallRecord) -> None: ...


class NullRecorder:
    def record(self, rec: CallRecord) -> None:
        return None


class ListRecorder:
    """In-memory recorder for tests."""

    def __init__(self) -> None:
        self.records: list[CallRecord] = []

    def record(self, rec: CallRecord) -> None:
        self.records.append(rec)


class DbCallRecorder:
    """Writes each call to llm_calls in its own short transaction.

    A logging failure must never break (or mask the outcome of) the LLM call
    itself, so errors here are logged and swallowed.
    """

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._factory = session_factory

    def record(self, rec: CallRecord) -> None:
        from app.models.provenance import LlmCall

        try:
            with self._factory() as db:
                db.add(LlmCall(**rec.__dict__))
                db.commit()
        except Exception as e:
            log.warning("llm_call_record_failed", error=f"{e.__class__.__name__}: {e}"[:300])


def estimate_cost(
    prices: dict[str, ModelPrice], model: str, input_tokens: int | None, output_tokens: int | None
) -> Decimal | None:
    price = prices.get(model)
    if price is None or input_tokens is None or output_tokens is None:
        return None
    usd = (
        Decimal(input_tokens) * Decimal(str(price.input_per_mtok))
        + Decimal(output_tokens) * Decimal(str(price.output_per_mtok))
    ) / Decimal(1_000_000)
    return usd.quantize(Decimal("0.000001"))


class LLMClient:
    def __init__(
        self,
        provider: LLMProvider,
        settings: Settings,
        recorder: CallRecorder | None = None,
        prompt_loader: Callable[[str], PromptTemplate] = load_prompt,
        routing: Callable[[], dict[str, Route]] | None = None,
    ) -> None:
        self.provider = provider
        self.settings = settings
        self.recorder = recorder or NullRecorder()
        self._load = prompt_loader
        # Role → Hermes agent, read per call so a change in Settings applies at once.
        self._routing = routing or (lambda: {})

    def route_for(self, role: str) -> Route:
        return self._routing().get(role, Route()) if role else Route()

    def model_for(self, tier: Tier) -> str:
        return str(getattr(self.settings.model_tiers, tier.value))

    def _call(
        self,
        prompt: PromptTemplate,
        messages: Sequence[Message],
        *,
        tier: Tier,
        actor: str,
        course_id: uuid.UUID | None,
        max_tokens: int | None,
        validate: Callable[[Completion], None] | None = None,
        role: str | None = None,
    ) -> Completion:
        route = self.route_for(prompt.role if role is None else role)
        model: str | None = self.model_for(tier) if route.model == "tier" else None
        started = time.perf_counter()
        status, error, completion = "ok", None, None
        try:
            completion = self.provider.complete(
                messages, model=model, agent=route.agent, max_tokens=max_tokens
            )
            if validate is not None:
                validate(completion)
            return completion
        except StructuredOutputError as e:
            status, error = "invalid_output", str(e)
            raise
        except LLMError as e:
            status, error = "error", str(e)
            raise
        finally:
            latency_ms = int((time.perf_counter() - started) * 1000)
            served = model or (completion.model if completion else f"{route.agent}'s own")
            in_tok = completion.input_tokens if completion else None
            out_tok = completion.output_tokens if completion else None
            rec = CallRecord(
                prompt_name=prompt.name,
                prompt_version=prompt.version,
                tier=tier.value,
                model=served,
                provider=self.provider.name,
                agent=route.agent,
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=estimate_cost(self.settings.llm_prices, served, in_tok, out_tok),
                latency_ms=latency_ms,
                status=status,
                error=error,
                created_by=actor,
                course_id=course_id,
            )
            log.info(
                "llm_call",
                prompt=f"{prompt.name}@v{prompt.version}",
                agent=route.agent,
                model=served,
                status=status,
                input_tokens=in_tok,
                output_tokens=out_tok,
                ms=latency_ms,
            )
            self.recorder.record(rec)

    def text(
        self,
        prompt_name: str,
        *,
        variables: dict[str, Any] | None = None,
        tier: Tier | None = None,
        actor: str = "app",
        course_id: uuid.UUID | None = None,
        max_tokens: int | None = None,
        role: str | None = None,
    ) -> str:
        prompt = self._load(prompt_name)
        messages = prompt.render(**(variables or {}))
        return self._call(
            prompt,
            messages,
            tier=tier or prompt.tier,
            actor=actor,
            course_id=course_id,
            max_tokens=max_tokens,
            role=role,
        ).text

    def structured[T: BaseModel](
        self,
        prompt_name: str,
        schema: type[T],
        *,
        variables: dict[str, Any] | None = None,
        tier: Tier | None = None,
        actor: str = "app",
        course_id: uuid.UUID | None = None,
        max_tokens: int | None = None,
        repair_attempts: int = 1,
        role: str | None = None,
    ) -> T:
        """Request JSON validated against `schema`; on failure, ask once to repair it."""
        prompt = self._load(prompt_name)
        rendered = prompt.render(**(variables or {}))
        last = rendered[-1]
        messages = [
            *rendered[:-1],
            Message("user", f"{last.content}\n\n{schema_instruction(schema)}"),
        ]
        use_tier = tier or prompt.tier
        parsed: list[T] = []
        replies: list[str] = []

        def validate(c: Completion) -> None:
            replies.append(c.text)
            try:
                parsed.append(parse_structured(c.text, schema))
            except ValidationError as e:
                raise StructuredOutputError(describe_error(e)) from e

        for attempt in range(repair_attempts + 1):
            try:
                self._call(
                    prompt,
                    messages,
                    tier=use_tier,
                    actor=actor,
                    course_id=course_id,
                    max_tokens=max_tokens,
                    validate=validate,
                    role=role,
                )
                return parsed[-1]
            except StructuredOutputError as e:
                if attempt == repair_attempts:
                    raise
                messages = [
                    *messages,
                    Message("assistant", replies[-1]),
                    Message(
                        "user",
                        f"That reply did not validate ({e}). Reply again with corrected JSON only.",
                    ),
                ]
        raise AssertionError("unreachable")


def build_llm_client(
    settings: Settings,
    recorder: CallRecorder | None = None,
    routing: Callable[[], dict[str, Route]] | None = None,
) -> LLMClient:
    provider = HermesProvider(
        base_url=settings.hermes_base_url,
        api_key=settings.hermes_api_key.get_secret_value(),
        upstream_provider=settings.hermes_provider,
        timeout_s=settings.hermes_timeout_s,
        agent_keys=lambda: agent_keys(settings),
    )
    return LLMClient(provider, settings, recorder, routing=routing)
