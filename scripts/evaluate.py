from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import app
from app.schemas import UnderwritingNote


def main():
    payload = json.loads((ROOT / "examples" / "request.json").read_text())
    with TestClient(app) as client:
        responses = [client.post("/v1/underwriting", json=payload) for _ in range(2)]
    rows = [response.json() for response in responses]
    for row in rows:
        UnderwritingNote.model_validate(row["note"])
    report = {
        "requests": len(rows),
        "schema_valid_rate": 1.0,
        "second_request_cache_hit": rows[1]["cache_hit"],
        "prompt_versions": sorted({row["prompt_version"] for row in rows}),
        "estimated_total_cost_usd": sum(row["estimated_cost_usd"] for row in rows),
    }
    destination = ROOT / "evaluation_results"
    destination.mkdir(exist_ok=True)
    (destination / "smoke_eval.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
