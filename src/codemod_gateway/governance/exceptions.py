"""Exception requests for teams that need more than the public API.

See docs/governance/exception-process.md. All three checks must pass:
pilot stability (from the events log), security, and harness isolation.
Approved requests become grants with an expiry in config/exceptions.yaml.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from codemod_gateway.guardrails.policy import PolicyConfig
from codemod_gateway.telemetry.metrics import MetricsSummary

# never granted, no matter what the data says
DENIED_CAPABILITIES = frozenset({"raw_output_access", "prompt_write_access", "disable_validation"})
HARNESS_CAPABILITIES = frozenset({"harness_access", "prompt_read_access", "prompt_write_access"})
SUPPORTED_CAPABILITIES = frozenset({"policy_override"}) | DENIED_CAPABILITIES | HARNESS_CAPABILITIES


@dataclass(frozen=True)
class StabilityCriteria:
    min_requests: int = 200
    min_acceptance_rate: float = 0.97
    max_model_error_rate: float = 0.01


@dataclass(frozen=True)
class ExceptionRequest:
    id: str
    team: str
    requested_by: str
    capability: str
    use_case: str
    overrides: dict[str, Any] = field(default_factory=dict)
    data_classification: str = "internal"  # public | internal | confidential | restricted
    duration_days: int = 90

    @classmethod
    def from_yaml(cls, path: Path) -> ExceptionRequest:
        return cls(**yaml.safe_load(path.read_text("utf-8")))


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class Decision:
    request_id: str
    approved: bool
    checks: tuple[Check, ...]
    expires: date | None = None

    def to_markdown(self) -> str:
        status = "APPROVED" if self.approved else "REJECTED"
        lines = [f"### Exception request `{self.request_id}`: **{status}**", ""]
        lines += ["| Check | Result | Detail |", "|---|---|---|"]
        for c in self.checks:
            lines.append(f"| {c.name} | {'pass' if c.passed else 'FAIL'} | {c.detail} |")
        if self.expires:
            lines += ["", f"Grant expires on **{self.expires.isoformat()}**."]
        return "\n".join(lines)


def _check_stability(team: MetricsSummary, crit: StabilityCriteria) -> Check:
    served = team.requests - team.blocked_pilot
    problems = []
    if served < crit.min_requests:
        problems.append(f"only {served} requests (< {crit.min_requests})")
    if team.acceptance_rate < crit.min_acceptance_rate:
        problems.append(f"acceptance {team.acceptance_rate:.1%} (< {crit.min_acceptance_rate:.0%})")
    err_rate = team.model_errors / served if served else 1.0
    if err_rate > crit.max_model_error_rate:
        problems.append(f"model error rate {err_rate:.1%}")
    if team.malformed_returned:
        problems.append(f"{team.malformed_returned} malformed outputs returned")
    detail = "; ".join(problems) or (
        f"{served} requests, acceptance {team.acceptance_rate:.1%}, 0 malformed returned"
    )
    return Check("pilot_stability", not problems, detail)


def _check_security(req: ExceptionRequest, base: PolicyConfig) -> Check:
    problems = []
    if req.capability in DENIED_CAPABILITIES:
        problems.append(f"capability {req.capability!r} bypasses guardrails")
    if req.data_classification == "restricted":
        problems.append("restricted data cannot be sent to the model")
    for prefix in req.overrides.get("allowed_path_prefixes", []):
        prefix = str(prefix)
        if any(prefix.startswith(f) or f.startswith(prefix) for f in base.forbidden_path_prefixes):
            problems.append(f"path prefix {prefix!r} overlaps a protected area")
    if req.overrides.get("allow_delete"):
        problems.append("allow_delete requires a separate security review")
    return Check("security", not problems, "; ".join(problems) or "no security risk identified")


def _check_isolation(req: ExceptionRequest, base: PolicyConfig) -> Check:
    problems = []
    if req.capability not in SUPPORTED_CAPABILITIES:
        problems.append(f"unknown capability {req.capability!r}")
    if req.capability in HARNESS_CAPABILITIES:
        problems.append("requires access to prompt structures / evaluation harness")
    try:
        base.with_overrides(req.overrides)
    except (ValueError, TypeError) as exc:
        problems.append(str(exc))
    return Check(
        "harness_isolation",
        not problems,
        "; ".join(problems) or "served entirely through public API overrides",
    )


def review(
    req: ExceptionRequest,
    team_metrics: MetricsSummary,
    base_policy: PolicyConfig | None = None,
    criteria: StabilityCriteria | None = None,
    today: date | None = None,
) -> Decision:
    base = base_policy or PolicyConfig()
    checks = (
        _check_stability(team_metrics, criteria or StabilityCriteria()),
        _check_security(req, base),
        _check_isolation(req, base),
    )
    approved = all(c.passed for c in checks)
    expires = (today or date.today()) + timedelta(days=req.duration_days) if approved else None
    return Decision(req.id, approved, checks, expires)


@dataclass(frozen=True)
class Grant:
    id: str
    team: str
    overrides: dict[str, Any]
    expires: date
    approved_by: str


def load_grants(path: Path, today: date | None = None) -> dict[str, Grant]:
    """Active grants keyed by team. Expired ones are skipped."""
    if not path.exists():
        return {}
    today = today or date.today()
    data = yaml.safe_load(path.read_text("utf-8")) or {}
    active: dict[str, Grant] = {}
    for row in data.get("grants", []):
        expires = row["expires"]
        if isinstance(expires, str):
            expires = date.fromisoformat(expires)
        if expires < today:
            continue
        active[row["team"]] = Grant(
            id=row["id"],
            team=row["team"],
            overrides=row.get("overrides", {}),
            expires=expires,
            approved_by=row["approved_by"],
        )
    return active
