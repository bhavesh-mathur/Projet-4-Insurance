from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterator

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import OpenAI

from .config import Settings
from .schemas import Recommendation, RiskFactor, UnderwritingNote, UnderwritingRequest


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int


@dataclass
class StreamPiece:
    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


class AzureOpenAIProvider:
    def __init__(self, settings: Settings):
        if not settings.azure_openai_endpoint:
            raise ValueError("AZURE_OPENAI_ENDPOINT is required")
        endpoint = settings.azure_openai_endpoint.rstrip("/") + "/openai/v1/"
        if settings.azure_openai_api_key:
            api_key = settings.azure_openai_api_key
        else:
            api_key = get_bearer_token_provider(
                DefaultAzureCredential(),
                "https://cognitiveservices.azure.com/.default",
            )
        self.client = OpenAI(
            base_url=endpoint,
            api_key=api_key,
            timeout=settings.request_timeout_seconds,
            max_retries=2,
        )

    def complete(self, deployment: str, system: str, user: str) -> Completion:
        response = self.client.chat.completions.create(
            model=deployment,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "underwriting_note",
                    "strict": True,
                    "schema": UnderwritingNote.model_json_schema(),
                },
            },
        )
        usage = response.usage
        return Completion(
            text=response.choices[0].message.content or "",
            input_tokens=int(usage.prompt_tokens if usage else 0),
            output_tokens=int(usage.completion_tokens if usage else 0),
        )

    def stream(self, deployment: str, system: str, user: str) -> Iterator[StreamPiece]:
        stream = self.client.chat.completions.create(
            model=deployment,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0,
            stream=True,
            stream_options={"include_usage": True},
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "underwriting_note",
                    "strict": True,
                    "schema": UnderwritingNote.model_json_schema(),
                },
            },
        )
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield StreamPiece(text=chunk.choices[0].delta.content)
            usage = getattr(chunk, "usage", None)
            if usage:
                yield StreamPiece(
                    input_tokens=int(usage.prompt_tokens or 0),
                    output_tokens=int(usage.completion_tokens or 0),
                )


class MockProvider:
    def _note(self, request: UnderwritingRequest) -> UnderwritingNote:
        has_claims = bool(request.claims)
        recommendation = (
            Recommendation.REFER if has_claims else Recommendation.PROVISIONAL_ACCEPT
        )
        return UnderwritingNote(
            application_summary=(
                f"Synthetic {request.line_of_business} application with "
                f"{len(request.claims)} disclosed claim(s)."
            ),
            material_risk_factors=[
                RiskFactor(
                    factor="Disclosed claims history" if has_claims else "No disclosed claims",
                    impact="increases_risk" if has_claims else "decreases_risk",
                    evidence_path="claims",
                )
            ],
            missing_information=[],
            recommendation=recommendation,
            recommendation_rationale="A human underwriter should verify the supplied evidence.",
            required_actions=["Verify application facts and supporting documents."],
            confidence=0.75,
            human_review_required=True,
            compliance_note="Decision support only; do not use protected characteristics.",
        )

    def complete(
        self, deployment: str, system: str, user: str, request: UnderwritingRequest | None = None
    ) -> Completion:
        if request is None:
            raise ValueError("Mock provider requires the parsed request")
        text = self._note(request).model_dump_json()
        return Completion(text=text, input_tokens=len(user) // 4, output_tokens=len(text) // 4)

    def stream(
        self, deployment: str, system: str, user: str, request: UnderwritingRequest | None = None
    ) -> Iterator[StreamPiece]:
        completion = self.complete(deployment, system, user, request)
        text = completion.text
        for start in range(0, len(text), 48):
            yield StreamPiece(text=text[start : start + 48])
        yield StreamPiece(
            input_tokens=completion.input_tokens,
            output_tokens=completion.output_tokens,
        )
