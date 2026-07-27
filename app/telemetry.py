from __future__ import annotations

import logging
import sys

import structlog
from prometheus_client import Counter, Histogram

REQUESTS = Counter(
    "underwriting_requests_total",
    "Underwriting requests",
    ["endpoint", "status", "deployment", "cache_hit"],
)
LATENCY = Histogram(
    "underwriting_request_duration_seconds",
    "End-to-end request latency",
    ["endpoint", "deployment"],
)
TOKENS = Counter(
    "underwriting_tokens_total",
    "Model tokens observed",
    ["deployment", "kind"],
)
REPAIRS = Counter(
    "underwriting_repairs_total",
    "Structured-output repair attempts",
    ["deployment", "outcome"],
)
COST = Counter(
    "underwriting_estimated_cost_usd_total",
    "Estimated model cost, not an Azure invoice",
    ["deployment"],
)


def configure_telemetry(connection_string: str, service_name: str, level: str) -> None:
    logging.basicConfig(stream=sys.stdout, level=level.upper(), format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
    )
    if connection_string:
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor(
            connection_string=connection_string,
            service_name=service_name,
        )


def logger():
    return structlog.get_logger()

