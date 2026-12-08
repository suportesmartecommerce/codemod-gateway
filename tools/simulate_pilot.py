#!/usr/bin/env python3
"""Generate the synthetic pilot dataset in data/simulated/.

Real pilot data can't be published, so this rebuilds the same *shape* of rollout
with made-up numbers: 2 teams in week 1, the bad prompt in week 2, pin + parser
in week 3, then gradual expansion.

The model outputs are synthetic but every one of them goes through the real
GuardrailPipeline, so the malformed counts in the report come from the actual
parser/validator and not from hardcoded rates.

    python tools/simulate_pilot.py && codemod-rollout-report \
        --events data/simulated/events.jsonl --velocity data/simulated/velocity.csv
"""

from __future__ import annotations

import csv
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from codemod_gateway.guardrails import GuardrailError, GuardrailPipeline
from codemod_gateway.telemetry.events import GenerationEvent

OUT = Path("data/simulated")
SEED = 1307
START = datetime(2026, 8, 3, 9, 0, tzinfo=UTC)  # a Monday

# week -> (teams, devs, requests, prompt version, validation enforced?, p(bad output))
PLAN = {
    1: (["payments-platform", "checkout-web"], 6, 140, "int-v3", False, 0.035),
    2: (["payments-platform", "checkout-web"], 7, 170, "int-v4", False, 0.21),  # INC-0001
    3: (["payments-platform", "checkout-web"], 7, 160, "int-v3", True, 0.03),
    4: (["payments-platform", "checkout-web", "ledger-core"], 11, 260, "int-v3", True, 0.022),
    5: (["payments-platform", "checkout-web", "ledger-core"], 14, 340, "int-v3", True, 0.015),
    6: (["payments-platform", "checkout-web", "ledger-core", "catalog-api"], 19, 470, "int-v3",
        True, 0.012),
    7: (["payments-platform", "checkout-web", "ledger-core", "catalog-api", "notifications"], 24,
        610, "int-v3", True, 0.009),
    8: (["payments-platform", "checkout-web", "ledger-core", "catalog-api", "notifications",
         "search-infra"], 29, 780, "int-v3", True, 0.008),
}

# merged PRs per week for the pilot devs (from the eng metrics export, rounded)
VELOCITY = {1: 25, 2: 29, 3: 28, 4: 46, 5: 57, 6: 80, 7: 99, 8: 121}


def good(rng: random.Random) -> str:
    body = {
        "schema_version": "1.0",
        "summary": "Port module",
        "changes": [{"path": f"src/mod_{rng.randint(1, 400)}.py", "action": "modify",
                     "content": "pass\n"}],
        "confidence": round(rng.uniform(0.5, 0.95), 2),
    }
    text = json.dumps(body)
    style = rng.random()
    if style < 0.25:
        return f"```json\n{text}\n```"
    if style < 0.35:
        return f"Here is the migrated file:\n{text}"
    return text


def bad(rng: random.Random, version: str) -> str:
    base = json.loads(good(rng).split("\n")[-1] if False else json.dumps({
        "schema_version": "1.0", "summary": "Port module",
        "changes": [{"path": "src/a.py", "action": "modify", "content": "x"}]}))
    if version == "int-v4":
        # the v4 prompt mostly produced invented / renamed fields
        variant = rng.choice(["extra", "renamed", "dup", "enum"])
    else:
        variant = rng.choice(["truncated", "two_blocks", "extra", "prose_only"])
    if variant == "extra":
        base["explanation"] = "converted blueprint to router"
        return json.dumps(base)
    if variant == "renamed":
        base["files"] = base.pop("changes")
        return json.dumps(base)
    if variant == "dup":
        return json.dumps(base)[:-1] + ', "summary": "again"}'
    if variant == "enum":
        base["changes"][0]["action"] = "update"
        return json.dumps(base)
    if variant == "truncated":
        return json.dumps(base)[:-12]
    if variant == "two_blocks":
        return f"```json\n{json.dumps(base)}\n```\n```json\n{json.dumps(base)}\n```"
    return "Sorry, I can't migrate this file without the imports."


def attempt(rng, pipeline, version, p_bad):
    raw = bad(rng, version) if rng.random() < p_bad else good(rng)
    try:
        pipeline.run(raw)
        return raw, None
    except GuardrailError as exc:
        return raw, str(exc.code)


def main() -> None:
    rng = random.Random(SEED)
    pipeline = GuardrailPipeline()
    OUT.mkdir(parents=True, exist_ok=True)
    events: list[GenerationEvent] = []

    for week, (teams, n_devs, n_req, version, enforced, p_bad) in PLAN.items():
        devs = [f"dev{i:02d}" for i in range(1, n_devs + 1)]
        week_start = START + timedelta(weeks=week - 1)
        for i in range(n_req):
            ts = week_start + timedelta(minutes=rng.randint(0, 5 * 24 * 60))
            team = teams[i % len(teams)]
            dev = rng.choice(devs)
            rid = f"w{week}-{i:04d}"
            common = dict(request_id=rid, team=team, developer=dev, prompt_version=version,
                          model="internal-model", latency_ms=round(rng.gauss(2400, 500), 1))

            raw, code = attempt(rng, pipeline, version, p_bad)
            if not enforced:
                # shadow mode: whatever json.loads accepted went to the developer
                try:
                    json.loads(raw)
                    outcome = "accepted"
                except ValueError:
                    outcome = "rejected"
                events.append(GenerationEvent(**common, outcome=outcome, attempts=1,
                                              error_code=code, validated=False,
                                              ts=ts.isoformat()))
                continue

            if code is None:
                events.append(GenerationEvent(**common, outcome="accepted", attempts=1,
                                              ts=ts.isoformat()))
                continue
            events.append(GenerationEvent(**common, outcome="retried", attempts=1,
                                          error_code=code, ts=ts.isoformat()))
            _, code2 = attempt(rng, pipeline, version, p_bad)
            events.append(GenerationEvent(**common, outcome="accepted" if code2 is None
                                          else "rejected", attempts=2, error_code=code2,
                                          ts=ts.isoformat()))

    events.sort(key=lambda e: e.ts)
    with (OUT / "events.jsonl").open("w", encoding="utf-8") as fh:
        for e in events:
            fh.write(e.to_json() + "\n")

    with (OUT / "velocity.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["week", "developers", "prs_merged"])
        for week, (_, n_devs, *_rest) in PLAN.items():
            iso = (START + timedelta(weeks=week - 1)).isocalendar()
            w.writerow([f"{iso.year}-W{iso.week:02d}", n_devs, VELOCITY[week]])

    print(f"wrote {len(events)} events to {OUT}/")


if __name__ == "__main__":
    main()
