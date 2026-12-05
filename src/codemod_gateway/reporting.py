"""Weekly report: malformed outputs vs velocity vs adoption."""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from codemod_gateway.telemetry.events import GenerationEvent
from codemod_gateway.telemetry.metrics import MetricsSummary, summarize


@dataclass(frozen=True)
class WeekRow:
    week: str
    summary: MetricsSummary
    prompt_versions: tuple[str, ...]
    validation: str
    prs_per_dev: float | None


def _iso_week(ts: str) -> str:
    d = datetime.fromisoformat(ts)
    year, week, _ = d.isocalendar()
    return f"{year}-W{week:02d}"


def load_velocity(path: Path | None) -> dict[str, float]:
    if path is None or not path.exists():
        return {}
    out: dict[str, float] = {}
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[row["week"]] = round(int(row["prs_merged"]) / int(row["developers"]), 2)
    return out


def weekly(events: list[GenerationEvent], velocity: dict[str, float]) -> list[WeekRow]:
    buckets: dict[str, list[GenerationEvent]] = defaultdict(list)
    for e in events:
        buckets[_iso_week(e.ts)].append(e)
    rows = []
    for week in sorted(buckets):
        evs = buckets[week]
        validated = {e.validated for e in evs if e.outcome != "blocked_pilot"}
        mode = "enforced" if validated == {True} else "shadow" if validated == {False} else "mixed"
        rows.append(
            WeekRow(
                week=week,
                summary=summarize(evs),
                prompt_versions=tuple(sorted({e.prompt_version for e in evs})),
                validation=mode,
                prs_per_dev=velocity.get(week),
            )
        )
    return rows


def render_markdown(rows: list[WeekRow], title: str = "Rollout report") -> str:
    lines = [
        f"# {title}",
        "",
        "| Week | Prompt | Validation | Teams | Devs | Requests | Raw malformed rate "
        "| Malformed caught | **Malformed returned** | Acceptance | PRs/dev/week |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        s = r.summary
        vel = f"{r.prs_per_dev:.2f}" if r.prs_per_dev is not None else "-"
        lines.append(
            f"| {r.week} | {', '.join(r.prompt_versions)} | {r.validation} | {s.active_teams} "
            f"| {s.active_developers} | {s.requests} | {s.raw_malformed_rate:.1%} "
            f"| {s.malformed_caught} | **{s.malformed_returned}** | {s.acceptance_rate:.1%} "
            f"| {vel} |"
        )
    if rows:
        first, last = rows[0], rows[-1]
        vels = [r.prs_per_dev for r in rows if r.prs_per_dev is not None]
        lines += [
            "",
            "## Headline",
            "",
            f"- Adoption: {first.summary.active_developers} -> {last.summary.active_developers} "
            f"developers, {first.summary.active_teams} -> {last.summary.active_teams} teams.",
            f"- Malformed outputs returned to developers in the last week: "
            f"**{last.summary.malformed_returned}** "
            f"(peak: {max(r.summary.malformed_returned for r in rows)}).",
        ]
        if vels:
            lines.append(
                f"- Velocity held steady: {min(vels):.2f}-{max(vels):.2f} merged PRs per "
                f"developer per week."
            )
    return "\n".join(lines) + "\n"
