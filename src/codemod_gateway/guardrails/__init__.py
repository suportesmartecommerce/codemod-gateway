"""parse -> validate -> policy.

Don't import anything from providers/, core/ or api/ in here.
tests/test_architecture.py will fail if you do.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from codemod_gateway.guardrails.errors import (
    ErrorCode,
    GuardrailError,
    MalformedOutputError,
    PolicyViolationError,
    SchemaViolationError,
)
from codemod_gateway.guardrails.policy import PolicyConfig, PolicyEngine
from codemod_gateway.guardrails.schema_parser import ParsedOutput, extract_json
from codemod_gateway.guardrails.validator import SchemaValidator


@dataclass(frozen=True)
class GuardedOutput:
    payload: dict[str, Any]
    extraction: str


class GuardrailPipeline:
    # used by the service and by the eval harness, so CI tests the same code

    def __init__(
        self,
        validator: SchemaValidator | None = None,
        policy: PolicyEngine | None = None,
    ) -> None:
        self.validator = validator or SchemaValidator()
        self.policy = policy or PolicyEngine()

    def run(self, raw_output: str, policy_config: PolicyConfig | None = None) -> GuardedOutput:
        parsed = extract_json(raw_output)
        self.validator.validate(parsed.payload)
        self.policy.check(parsed.payload, policy_config)
        return GuardedOutput(payload=parsed.payload, extraction=parsed.extraction)


__all__ = [
    "ErrorCode",
    "GuardedOutput",
    "GuardrailError",
    "GuardrailPipeline",
    "MalformedOutputError",
    "ParsedOutput",
    "PolicyConfig",
    "PolicyEngine",
    "PolicyViolationError",
    "SchemaValidator",
    "SchemaViolationError",
    "extract_json",
]
