from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from .schemas import UnderwritingRequest


@dataclass(frozen=True)
class RenderedPrompt:
    variant: str
    version: str
    system: str
    user: str


class PromptRegistry:
    def __init__(self, path: Path, candidate_percent: int):
        self.path = path
        self.candidate_percent = candidate_percent
        self._payload = yaml.safe_load(path.read_text(encoding="utf-8"))

    def assignment(self, request_id: str) -> str:
        bucket = int(hashlib.sha256(request_id.encode()).hexdigest()[:8], 16) % 100
        return "v2" if bucket < self.candidate_percent else "v1"

    def render(self, request: UnderwritingRequest) -> RenderedPrompt:
        variant = self.assignment(request.request_id)
        spec = self._payload["variants"][variant]
        application = request.model_dump_json(indent=2)
        return RenderedPrompt(
            variant=variant,
            version=str(spec["version"]),
            system=spec["system"].strip(),
            user=spec["user"].replace("{{APPLICATION_JSON}}", application).strip(),
        )

    def public_metadata(self) -> dict:
        return {
            "active_version": self._payload["active_version"],
            "candidate_allocation_percent": self.candidate_percent,
            "variants": {
                key: {
                    "version": value["version"],
                    "allocation_name": value["allocation_name"],
                }
                for key, value in self._payload["variants"].items()
            },
        }

    def fingerprint(self) -> str:
        canonical = json.dumps(self._payload, sort_keys=True).encode()
        return hashlib.sha256(canonical).hexdigest()[:16]

