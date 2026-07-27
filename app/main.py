from __future__ import annotations

import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .cache import MemoryCache, RedisCache
from .config import get_settings
from .prompts import PromptRegistry
from .routing import ModelRouter
from .schemas import ServiceResponse, UnderwritingRequest
from .service import UnderwritingService
from .telemetry import configure_telemetry, logger

settings = get_settings()
configure_telemetry(
    settings.applicationinsights_connection_string,
    settings.otel_service_name,
    settings.log_level,
)
log = logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    registry = PromptRegistry(settings.prompt_config_path, settings.prompt_ab_percent_v2)
    cache = (
        RedisCache(settings.redis_url, settings.cache_ttl_seconds)
        if settings.redis_url
        else MemoryCache(settings.cache_ttl_seconds)
    )
    app.state.registry = registry
    app.state.service = UnderwritingService(
        settings, registry, ModelRouter(settings), cache
    )
    yield


app = FastAPI(
    title="Azure Streaming Underwriting GenAI API",
    version="1.0.0",
    description="Streams and validates structured underwriting notes.",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_id_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.error("unhandled_error", error_type=type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_ERROR", "message": "Request failed."}},
    )


@app.get("/health")
def health():
    return {"status": "ok", "provider": settings.model_provider}


@app.get("/ready")
def ready(request: Request):
    return {
        "status": "ready",
        "provider": settings.model_provider,
        "prompt_fingerprint": request.app.state.registry.fingerprint(),
    }


@app.get("/v1/prompts")
def prompts(request: Request):
    return request.app.state.registry.public_metadata()


@app.post("/v1/underwriting", response_model=ServiceResponse)
def underwriting(payload: UnderwritingRequest, request: Request):
    try:
        return request.app.state.service.execute(payload, "sync")
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def encode_sse(event: str, data: dict | str) -> str:
    encoded = json.dumps(data, separators=(",", ":"))
    return f"event: {event}\ndata: {encoded}\n\n"


@app.post("/v1/underwriting/stream")
def underwriting_stream(payload: UnderwritingRequest, request: Request):
    def events():
        for event, data in request.app.state.service.stream(payload):
            yield encode_sse(event, data)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

