from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class Recommendation(str, Enum):
    REFER = "REFER"
    PROVISIONAL_ACCEPT = "PROVISIONAL_ACCEPT"
    REQUEST_INFORMATION = "REQUEST_INFORMATION"
    DECLINE_REVIEW = "DECLINE_REVIEW"


class Claim(BaseModel):
    type: str = Field(min_length=2, max_length=80)
    year: int = Field(ge=1900, le=2100)
    amount_usd: float = Field(ge=0)
    status: Literal["open", "closed", "unknown"]


class UnderwritingRequest(BaseModel):
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{6,80}$")
    line_of_business: Literal["homeowners", "commercial_property", "auto", "life"]
    applicant: dict[str, Any]
    risk: dict[str, Any]
    claims: list[Claim] = Field(default_factory=list, max_length=25)
    requested_coverage: dict[str, Any]
    additional_context: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def block_obvious_protected_fields(self) -> "UnderwritingRequest":
        forbidden = {"race", "religion", "ethnicity", "sexual_orientation"}
        supplied = {key.lower() for key in self.applicant}
        if supplied.intersection(forbidden):
            raise ValueError("Protected-class fields are not accepted by this demo")
        return self


class RiskFactor(BaseModel):
    factor: str = Field(min_length=3, max_length=160)
    impact: Literal["increases_risk", "decreases_risk", "uncertain"]
    evidence_path: str = Field(
        min_length=2,
        max_length=160,
        description="JSON-style input path supporting the factor",
    )


class UnderwritingNote(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    application_summary: str = Field(min_length=20, max_length=1200)
    material_risk_factors: list[RiskFactor] = Field(min_length=1, max_length=12)
    missing_information: list[str] = Field(default_factory=list, max_length=12)
    recommendation: Recommendation
    recommendation_rationale: str = Field(min_length=20, max_length=1200)
    required_actions: list[str] = Field(min_length=1, max_length=12)
    confidence: float = Field(ge=0, le=1)
    human_review_required: Literal[True] = True
    compliance_note: str = Field(min_length=15, max_length=500)

    @model_validator(mode="after")
    def information_request_has_missing_items(self) -> "UnderwritingNote":
        if self.recommendation == Recommendation.REQUEST_INFORMATION and not self.missing_information:
            raise ValueError("REQUEST_INFORMATION requires at least one missing item")
        return self


class ServiceResponse(BaseModel):
    request_id: str
    prompt_variant: str
    prompt_version: str
    deployment: str
    route_reason: str
    cache_hit: bool
    repair_attempts: int
    latency_ms: float
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    note: UnderwritingNote

