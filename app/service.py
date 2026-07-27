from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Iterator

from pydantic import ValidationError

from .cache import CacheBackend, cache_key
from .config import Settings
from .prompts import PromptRegistry
from .provider import AzureOpenAIProvider, Completion, MockProvider
from .routing import ModelRouter, Route
from .schemas import ServiceResponse, UnderwritingNote, UnderwritingRequest
from .telemetry import COST, LATENCY, REPAIRS, REQUESTS, TOKENS, logger


@dataclass
class Context:
    prompt_variant: str
    prompt_version: str
    system: str
    user: str
    route: Route
    cache_key: str


class UnderwritingService:
    def __init__(
        self,
        settings: Settings,
        registry: PromptRegistry,
        router: ModelRouter,
        cache: CacheBackend,
    ):
        self.settings = settings
        self.registry = registry
        self.router = router
        self.cache = cache
        self.provider = (
            AzureOpenAIProvider(settings)
            if settings.model_provider == "azure"
            else MockProvider()
        )
        self.log = logger()

    def context(self, request: UnderwritingRequest) -> Context:
        prompt = self.registry.render(request)
        route = self.router.select(request)
        key = cache_key(
            request.model_dump_json(),
            self.registry.fingerprint() + ":" + prompt.version,
            route.deployment,
        )
        return Context(
            prompt.variant,
            prompt.version,
            prompt.system,
            prompt.user,
            route,
            key,
        )

    def _cost(self, tier: str, input_tokens: int, output_tokens: int) -> float:
        if tier == "capable":
            input_price = self.settings.capable_input_usd_per_million
            output_price = self.settings.capable_output_usd_per_million
        else:
            input_price = self.settings.economy_input_usd_per_million
            output_price = self.settings.economy_output_usd_per_million
        return (input_tokens * input_price + output_tokens * output_price) / 1_000_000

    def _complete(self, request: UnderwritingRequest, context: Context) -> Completion:
        if isinstance(self.provider, MockProvider):
            return self.provider.complete(
                context.route.deployment, context.system, context.user, request
            )
        return self.provider.complete(context.route.deployment, context.system, context.user)

    def _validate_or_repair(
        self,
        request: UnderwritingRequest,
        context: Context,
        initial: Completion,
    ) -> tuple[UnderwritingNote, int, int, int]:
        text = initial.text
        total_in, total_out = initial.input_tokens, initial.output_tokens
        for attempt in range(self.settings.max_repair_attempts + 1):
            try:
                return UnderwritingNote.model_validate_json(text), attempt, total_in, total_out
            except (ValidationError, ValueError, json.JSONDecodeError) as exc:
                if attempt >= self.settings.max_repair_attempts:
                    REPAIRS.labels(context.route.deployment, "failed").inc()
                    raise ValueError(f"Structured output invalid after repair: {exc}") from exc
                REPAIRS.labels(context.route.deployment, "attempted").inc()
                repair_user = (
                    "Repair the candidate JSON so it strictly matches this schema. "
                    "Do not add facts. Return JSON only.\nSCHEMA:\n"
                    + json.dumps(UnderwritingNote.model_json_schema())
                    + "\nCANDIDATE:\n"
                    + text
                )
                if isinstance(self.provider, MockProvider):
                    repaired = self.provider.complete(
                        context.route.deployment, context.system, context.user, request
                    )
                else:
                    repaired = self.provider.complete(
                        context.route.deployment, context.system, repair_user
                    )
                text = repaired.text
                total_in += repaired.input_tokens
                total_out += repaired.output_tokens
        raise AssertionError("unreachable")

    def execute(self, request: UnderwritingRequest, endpoint: str) -> ServiceResponse:
        started = time.perf_counter()
        ctx = self.context(request)
        cached = self.cache.get(ctx.cache_key)
        if cached:
            response = ServiceResponse.model_validate(cached)
            response.cache_hit = True
            self._record(response, endpoint, "ok", time.perf_counter() - started)
            return response
        initial = self._complete(request, ctx)
        note, repairs, input_tokens, output_tokens = self._validate_or_repair(
            request, ctx, initial
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        response = ServiceResponse(
            request_id=request.request_id,
            prompt_variant=ctx.prompt_variant,
            prompt_version=ctx.prompt_version,
            deployment=ctx.route.deployment,
            route_reason=ctx.route.reason,
            cache_hit=False,
            repair_attempts=repairs,
            latency_ms=elapsed_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=self._cost(ctx.route.tier, input_tokens, output_tokens),
            note=note,
        )
        self.cache.set(ctx.cache_key, response.model_dump(mode="json"))
        self._record(response, endpoint, "ok", elapsed_ms / 1000)
        return response

    def stream(self, request: UnderwritingRequest) -> Iterator[tuple[str, dict | str]]:
        started = time.perf_counter()
        ctx = self.context(request)
        yield "meta", {
            "request_id": request.request_id,
            "prompt_variant": ctx.prompt_variant,
            "prompt_version": ctx.prompt_version,
            "deployment": ctx.route.deployment,
            "delta_is_unvalidated_preview": True,
        }
        cached = self.cache.get(ctx.cache_key)
        if cached:
            response = ServiceResponse.model_validate(cached)
            response.cache_hit = True
            yield "final", response.model_dump(mode="json")
            yield "done", {"request_id": request.request_id}
            self._record(response, "stream", "ok", time.perf_counter() - started)
            return

        pieces: list[str] = []
        stream_input_tokens = 0
        stream_output_tokens = 0
        if isinstance(self.provider, MockProvider):
            chunks = self.provider.stream(
                ctx.route.deployment, ctx.system, ctx.user, request
            )
        else:
            chunks = self.provider.stream(ctx.route.deployment, ctx.system, ctx.user)
        for piece in chunks:
            stream_input_tokens += piece.input_tokens
            stream_output_tokens += piece.output_tokens
            if piece.text:
                pieces.append(piece.text)
                yield "delta", piece.text

        text = "".join(pieces)
        initial = Completion(
            text=text,
            input_tokens=stream_input_tokens or len(ctx.user) // 4,
            output_tokens=stream_output_tokens or len(text) // 4,
        )
        try:
            note, repairs, input_tokens, output_tokens = self._validate_or_repair(
                request, ctx, initial
            )
            if repairs:
                yield "repair", {"attempts": repairs}
            elapsed_ms = (time.perf_counter() - started) * 1000
            response = ServiceResponse(
                request_id=request.request_id,
                prompt_variant=ctx.prompt_variant,
                prompt_version=ctx.prompt_version,
                deployment=ctx.route.deployment,
                route_reason=ctx.route.reason,
                cache_hit=False,
                repair_attempts=repairs,
                latency_ms=elapsed_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=self._cost(ctx.route.tier, input_tokens, output_tokens),
                note=note,
            )
            self.cache.set(ctx.cache_key, response.model_dump(mode="json"))
            yield "final", response.model_dump(mode="json")
            yield "done", {"request_id": request.request_id}
            self._record(response, "stream", "ok", elapsed_ms / 1000)
        except Exception as exc:
            REQUESTS.labels("stream", "error", ctx.route.deployment, "false").inc()
            self.log.error(
                "underwriting_stream_failed",
                request_id=request.request_id,
                error_type=type(exc).__name__,
            )
            yield "error", {
                "request_id": request.request_id,
                "code": "INVALID_MODEL_OUTPUT",
                "message": "The model output could not be validated.",
            }
            yield "done", {"request_id": request.request_id}

    def _record(
        self, response: ServiceResponse, endpoint: str, status: str, elapsed_seconds: float
    ) -> None:
        cache_label = str(response.cache_hit).lower()
        REQUESTS.labels(endpoint, status, response.deployment, cache_label).inc()
        LATENCY.labels(endpoint, response.deployment).observe(elapsed_seconds)
        TOKENS.labels(response.deployment, "input").inc(response.input_tokens)
        TOKENS.labels(response.deployment, "output").inc(response.output_tokens)
        COST.labels(response.deployment).inc(response.estimated_cost_usd)
        self.log.info(
            "underwriting_request_complete",
            request_id=response.request_id,
            endpoint=endpoint,
            deployment=response.deployment,
            prompt_version=response.prompt_version,
            cache_hit=response.cache_hit,
            repair_attempts=response.repair_attempts,
            latency_ms=round(response.latency_ms, 2),
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            estimated_cost_usd=response.estimated_cost_usd,
        )
