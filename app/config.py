from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    model_provider: str = "mock"
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_economy_deployment: str = "gpt-4.1-mini"
    azure_openai_capable_deployment: str = "gpt-4.1"
    azure_openai_api_version: str = "2025-04-01-preview"
    prompt_config_path: Path = Path("prompts/underwriting_prompts.yaml")
    prompt_ab_percent_v2: int = Field(default=20, ge=0, le=100)
    max_repair_attempts: int = Field(default=2, ge=0, le=3)
    request_timeout_seconds: int = 90
    cache_ttl_seconds: int = 900
    redis_url: str = ""
    enable_semantic_cache: bool = False
    semantic_cache_threshold: float = Field(default=0.92, ge=0, le=1)
    economy_input_usd_per_million: float = 0.40
    economy_output_usd_per_million: float = 1.60
    capable_input_usd_per_million: float = 2.00
    capable_output_usd_per_million: float = 8.00
    applicationinsights_connection_string: str = ""
    otel_service_name: str = "underwriting-genai-api"
    allow_input_output_logging: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()

