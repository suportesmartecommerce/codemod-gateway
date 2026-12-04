"""Guardrail errors. ``code`` is what metrics/alerts group by, keep it stable."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class ErrorCode(StrEnum):
    EMPTY_OUTPUT = "empty_output"
    TOO_LARGE = "too_large"
    NOT_JSON = "not_json"
    AMBIGUOUS_JSON = "ambiguous_json"
    NOT_OBJECT = "not_object"
    DUPLICATE_KEY = "duplicate_key"
    NON_FINITE_NUMBER = "non_finite_number"
    SCHEMA_VIOLATION = "schema_violation"
    POLICY_VIOLATION = "policy_violation"


@dataclass
class GuardrailError(Exception):
    code: ErrorCode
    detail: str
    violations: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.code}: {self.detail}"


class MalformedOutputError(GuardrailError):
    pass


class SchemaViolationError(GuardrailError):
    pass


class PolicyViolationError(GuardrailError):
    pass
