from pathlib import Path

from app.prompts import PromptRegistry
from app.schemas import UnderwritingRequest


def test_ab_assignment_is_stable():
    registry = PromptRegistry(Path("prompts/underwriting_prompts.yaml"), 20)
    assert registry.assignment("stable-request") == registry.assignment("stable-request")


def test_prompt_contains_application():
    registry = PromptRegistry(Path("prompts/underwriting_prompts.yaml"), 20)
    request = UnderwritingRequest(
        request_id="request-001",
        line_of_business="auto",
        applicant={"age_band": "35-44"},
        risk={"vehicle_year": 2022},
        requested_coverage={"limit_usd": 50000},
    )
    rendered = registry.render(request)
    assert "vehicle_year" in rendered.user

