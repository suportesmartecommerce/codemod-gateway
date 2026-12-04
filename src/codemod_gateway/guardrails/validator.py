"""JSON Schema validation of model output.

Only knows about schemas/*.json. Nothing about prompts or models, on purpose:
changing a prompt can't change what we accept.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from codemod_gateway.guardrails.errors import ErrorCode, SchemaViolationError

DEFAULT_SCHEMA = "change_set.v1.json"


@lru_cache(maxsize=8)
def load_schema(name: str = DEFAULT_SCHEMA) -> dict[str, Any]:
    raw = resources.files("codemod_gateway.schemas").joinpath(name).read_text("utf-8")
    schema = json.loads(raw)
    Draft202012Validator.check_schema(schema)
    return schema


class SchemaValidator:
    def __init__(self, schema_name: str = DEFAULT_SCHEMA) -> None:
        self.schema_name = schema_name
        self._validator = Draft202012Validator(
            load_schema(schema_name), format_checker=FormatChecker()
        )

    def validate(self, payload: dict[str, Any]) -> None:
        errors = sorted(self._validator.iter_errors(payload), key=lambda e: list(e.absolute_path))
        if errors:
            violations = [
                f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
                for e in errors
            ]
            raise SchemaViolationError(
                ErrorCode.SCHEMA_VIOLATION,
                f"{len(violations)} schema violation(s) against {self.schema_name}",
                violations,
            )
