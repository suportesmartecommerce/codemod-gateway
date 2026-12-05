"""CLI entry points (see [project.scripts] in pyproject.toml)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from codemod_gateway.core.config import load_settings
from codemod_gateway.governance.exceptions import ExceptionRequest, review
from codemod_gateway.guardrails import GuardrailPipeline, PolicyEngine
from codemod_gateway.providers.loader import load_bundle
from codemod_gateway.reporting import load_velocity, render_markdown, weekly
from codemod_gateway.telemetry.events import read_events
from codemod_gateway.telemetry.metrics import summarize


def _write_step_summary(markdown: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(markdown + "\n")


def eval_gate_main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="CI gate: replay the evaluation corpus.")
    p.add_argument("--config", type=Path, default=Path("config/gateway.yaml"))
    p.add_argument("--bundle", default=None, help="provider bundle (default: from config)")
    p.add_argument("--json-out", type=Path, default=None)
    args = p.parse_args(argv)

    settings = load_settings(args.config)
    harness = load_bundle(args.bundle or settings.provider_bundle).harness()
    pipeline = GuardrailPipeline(policy=PolicyEngine(settings.policy))
    cases = list(harness.load_cases())
    report = harness.run(pipeline, cases)

    md = [
        f"## Schema evaluation gate ({report.harness})",
        "",
        f"- cases: **{report.total}**",
        f"- malformed outputs leaked through guardrails: **{len(report.leaked)}** (must be 0)",
        f"- valid outputs falsely rejected: **{len(report.false_rejects)}**",
        f"- rejected with unexpected error code: **{len(report.wrong_code)}**",
    ]
    failing = [r for r in report.results if not r.passed]
    if failing:
        md += ["", "| case | expected | actual | code | detail |", "|---|---|---|---|---|"]
        md += [
            f"| {r.case_id} | {r.expected} | {r.actual} | {r.code} | {r.detail[:80]} |"
            for r in failing
        ]
    text = "\n".join(md)
    print(text)
    _write_step_summary(text)

    if args.json_out:
        args.json_out.write_text(
            json.dumps([r.__dict__ for r in report.results], indent=2), encoding="utf-8"
        )
    if report.total == 0:
        print("::error::evaluation corpus is empty", file=sys.stderr)
        return 1
    return 0 if report.ok else 1


def rollout_report_main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Weekly safety vs. speed rollout report.")
    p.add_argument("--events", type=Path, required=True)
    p.add_argument("--velocity", type=Path, default=None)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--title", default="Rollout report")
    args = p.parse_args(argv)

    rows = weekly(read_events(args.events), load_velocity(args.velocity))
    md = render_markdown(rows, args.title)
    if args.out:
        args.out.write_text(md, encoding="utf-8")
    print(md)
    return 0


def review_exception_main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Review an API exception request against pilot data.")
    p.add_argument("--request", type=Path, required=True)
    p.add_argument("--events", type=Path, required=True)
    p.add_argument("--config", type=Path, default=Path("config/gateway.yaml"))
    args = p.parse_args(argv)

    settings = load_settings(args.config)
    req = ExceptionRequest.from_yaml(args.request)
    team_metrics = summarize(read_events(args.events), team=req.team)
    decision = review(req, team_metrics, base_policy=settings.policy)
    md = decision.to_markdown()
    print(md)
    _write_step_summary(md)
    return 0 if decision.approved else 2
