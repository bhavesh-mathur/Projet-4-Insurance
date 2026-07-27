from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .schemas import UnderwritingRequest


@dataclass(frozen=True)
class Route:
    deployment: str
    tier: str
    reason: str


class ModelRouter:
    """Auditable local policy; replace with a tested RouteLLM adapter if desired."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def select(self, request: UnderwritingRequest) -> Route:
        open_claims = sum(claim.status == "open" for claim in request.claims)
        long_context = len(request.additional_context or "") > 800
        complex_case = (
            len(request.claims) >= 3
            or open_claims > 0
            or long_context
            or request.line_of_business in {"commercial_property", "life"}
        )
        if complex_case:
            return Route(
                self.settings.azure_openai_capable_deployment,
                "capable",
                "complexity policy: claims, context, or line of business",
            )
        return Route(
            self.settings.azure_openai_economy_deployment,
            "economy",
            "complexity policy: standard case",
        )

