import pytest
from pydantic import ValidationError

from app.schemas import UnderwritingRequest


def test_protected_field_is_rejected():
    with pytest.raises(ValidationError):
        UnderwritingRequest(
            request_id="request-001",
            line_of_business="homeowners",
            applicant={"race": "not-allowed"},
            risk={"property_type": "house"},
            requested_coverage={"limit_usd": 100000},
        )

