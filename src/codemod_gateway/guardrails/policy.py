"""Policy checks on top of the schema.

Schema says the output has the right shape, policy says whether we let a
generated change touch those files at all.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath
from typing import Any

from codemod_gateway.guardrails.errors import ErrorCode, PolicyViolationError

_SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "generic_api_key": re.compile(
        r"(?i)\b(api[_-]?key|secret)\s*[:=]\s*['\"][A-Za-z0-9_\-]{20,}['\"]"
    ),
}


@dataclass(frozen=True)
class PolicyConfig:
    max_changes: int = 20
    allowed_path_prefixes: tuple[str, ...] = ("src/", "tests/", "lib/", "app/")
    forbidden_path_prefixes: tuple[str, ...] = (
        ".github/",
        "infra/",
        "deploy/",
        "secrets/",
        "eval/",
        "prompts/",
    )
    allow_delete: bool = False
    scan_for_secrets: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    def with_overrides(self, overrides: dict[str, Any]) -> PolicyConfig:
        # only these can be changed by an exception grant, see governance/
        allowed = {"max_changes", "allowed_path_prefixes", "allow_delete"}
        unknown = set(overrides) - allowed
        if unknown:
            raise ValueError(f"overrides not permitted for: {sorted(unknown)}")
        clean = {
            k: tuple(v) if isinstance(v, list) else v for k, v in overrides.items()
        }
        return replace(self, **clean)


class PolicyEngine:
    def __init__(self, config: PolicyConfig | None = None) -> None:
        self.config = config or PolicyConfig()

    def check(self, payload: dict[str, Any], config: PolicyConfig | None = None) -> None:
        cfg = config or self.config
        violations: list[str] = []
        changes = payload.get("changes", [])

        if len(changes) > cfg.max_changes:
            violations.append(f"too many changes: {len(changes)} > {cfg.max_changes}")

        for i, change in enumerate(changes):
            path = str(change.get("path", ""))
            parts = PurePosixPath(path).parts
            if path.startswith("/") or ".." in parts:
                violations.append(f"changes/{i}: path traversal or absolute path {path!r}")
                continue
            if any(path.startswith(p) for p in cfg.forbidden_path_prefixes):
                violations.append(f"changes/{i}: path {path!r} is in a protected area")
            elif not any(path.startswith(p) for p in cfg.allowed_path_prefixes):
                violations.append(f"changes/{i}: path {path!r} is outside allowed prefixes")
            if change.get("action") == "delete" and not cfg.allow_delete:
                violations.append(f"changes/{i}: delete actions are disabled during the pilot")
            if cfg.scan_for_secrets:
                content = str(change.get("content", ""))
                for name, pattern in _SECRET_PATTERNS.items():
                    if pattern.search(content):
                        violations.append(f"changes/{i}: content matches secret pattern {name!r}")

        if violations:
            raise PolicyViolationError(
                ErrorCode.POLICY_VIOLATION, f"{len(violations)} policy violation(s)", violations
            )
