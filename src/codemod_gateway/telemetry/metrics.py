"""Counters for the weekly report, /v1/metrics and exception reviews."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from codemod_gateway.guardrails.errors import ErrorCode
from codemod_gateway.telemetry.events import GenerationEvent

# error codes that mean the model output itself was broken (not policy)
MALFORMED_CODES = frozenset(
    {
        ErrorCode.EMPTY_OUTPUT,
        ErrorCode.TOO_LARGE,
        ErrorCode.NOT_JSON,
        ErrorCode.AMBIGUOUS_JSON,
        ErrorCode.NOT_OBJECT,
        ErrorCode.DUPLICATE_KEY,
        ErrorCode.NON_FINITE_NUMBER,
        ErrorCode.SCHEMA_VIOLATION,
    }
)


@dataclass
class MetricsSummary:
    requests: int = 0
    accepted: int = 0
    rejected: int = 0
    model_errors: int = 0
    blocked_pilot: int = 0
    attempts: int = 0
    malformed_returned: int = 0  # reached a developer. should always be 0 now
    malformed_caught: int = 0
    active_teams: int = 0
    active_developers: int = 0
    error_codes: dict[str, int] = field(default_factory=dict)
    by_team: dict[str, int] = field(default_factory=dict)

    @property
    def served(self) -> int:
        return self.requests - self.blocked_pilot

    @property
    def acceptance_rate(self) -> float:
        return round(self.accepted / self.served, 4) if self.served else 0.0

    @property
    def raw_malformed_rate(self) -> float:
        bad = self.malformed_caught + self.malformed_returned
        return round(bad / self.attempts, 4) if self.attempts else 0.0

    def as_dict(self) -> dict[str, object]:
        return {
            "requests": self.requests,
            "accepted": self.accepted,
            "rejected": self.rejected,
            "model_errors": self.model_errors,
            "blocked_pilot": self.blocked_pilot,
            "attempts": self.attempts,
            "malformed_returned": self.malformed_returned,
            "malformed_caught": self.malformed_caught,
            "acceptance_rate": self.acceptance_rate,
            "raw_malformed_rate": self.raw_malformed_rate,
            "active_teams": self.active_teams,
            "active_developers": self.active_developers,
            "error_codes": self.error_codes,
            "by_team": self.by_team,
        }


def summarize(events: Iterable[GenerationEvent], team: str | None = None) -> MetricsSummary:
    s = MetricsSummary()
    codes: Counter[str] = Counter()
    teams: Counter[str] = Counter()
    devs: set[str] = set()
    for e in events:
        if team is not None and e.team != team:
            continue
        if e.outcome == "blocked_pilot":
            s.requests += 1
            s.blocked_pilot += 1
            continue
        s.attempts += 1
        malformed = bool(e.error_code and e.error_code in MALFORMED_CODES)
        if e.error_code:
            codes[e.error_code] += 1
        if e.outcome == "retried":
            # same request, earlier attempt
            s.malformed_caught += int(malformed)
            continue
        s.requests += 1
        teams[e.team] += 1
        devs.add(e.developer)
        if e.outcome == "accepted":
            s.accepted += 1
            # can only happen with shadow mode data
            s.malformed_returned += int(malformed and not e.validated)
        elif e.outcome == "rejected":
            s.rejected += 1
            s.malformed_caught += int(malformed)
        else:
            s.model_errors += 1
    s.active_teams = len(teams)
    s.active_developers = len(devs)
    s.error_codes = dict(codes.most_common())
    s.by_team = dict(teams.most_common())
    return s
