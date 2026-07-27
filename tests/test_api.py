import json

from fastapi.testclient import TestClient

from app.main import app


def payload():
    return {
        "request_id": "api-test-001",
        "line_of_business": "homeowners",
        "applicant": {"age_band": "35-44"},
        "risk": {"property_type": "detached_house"},
        "claims": [],
        "requested_coverage": {"limit_usd": 250000},
    }


def test_sync_returns_validated_note():
    with TestClient(app) as client:
        response = client.post("/v1/underwriting", json=payload())
        assert response.status_code == 200
        assert response.json()["note"]["human_review_required"] is True


def test_stream_has_final_and_done():
    with TestClient(app) as client:
        with client.stream("POST", "/v1/underwriting/stream", json=payload()) as response:
            body = "".join(response.iter_text())
        assert "event: final" in body
        assert "event: done" in body

