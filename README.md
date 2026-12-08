# codemod-gateway

[![ci](https://github.com/suportesmartecommerce/codemod-gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/suportesmartecommerce/codemod-gateway/actions/workflows/ci.yml)

Small HTTP service that sits between our developers and an LLM and is the only way
generated code gets into the migration branches. I built it while leading the
rollout of automated code generation for a large codebase migration (Flask/Py3.8
services moving to FastAPI/Py3.12, plus a pile of legacy batch jobs).

The model is treated as an untrusted dependency. Whatever it returns goes through a
parser, a JSON Schema check and a policy check that all live **outside** the model
layer. If any of those fail, the caller gets a 422 with the reason, never the output.

This repo is the public part of that work. The production prompt templates and the
live evaluation harness stay in a private package and get plugged in at runtime
(more on that below).

## Why

At the start of the migration a few teams were already pasting model output straight
into PRs. Most of it was fine. The part that wasn't fine was hard to spot: an extra
field here, a renamed key there, a duplicated `summary` where the last one silently
won. Our tooling consumed that JSON, so bad shapes turned into broken codemods.

Two things were needed before we could open it up to more teams:

1. a single entry point with a strict contract, so "the model said so" stops being an
   argument, and
2. numbers that show whether it is safe *and* not slowing people down.

## How it works

```
 client --> POST /v1/migrations:generate
              |
              |- pilot gate          (team must be enrolled)
              |- prompt provider     (version is pinned in config)
              |- model client        (demo / anthropic / internal)
              |- guardrails
              |    |- schema_parser  (exactly one JSON object, no dup keys, no NaN)
              |    |- validator      (JSON Schema 2020-12, additionalProperties: false)
              |    `- policy         (allowed paths, no deletes, secret scan)
              |- 1 retry on guardrail failure, same pinned prompt
              `- events -> metrics + alerts
```

Layer rules are enforced by `tests/test_architecture.py`: `guardrails/` can't import
anything from the model/prompt/service side. That was a deliberate call after the
incident below, the validator should not be something a prompt change can weaken.

### Public vs private

| Public (this repo)                       | Private (internal package)               |
|------------------------------------------|------------------------------------------|
| HTTP API, request/response models        | production prompt templates and versions |
| guardrail pipeline + response schema     | live evaluation harness + golden sets    |
| provider *contracts* (`providers/base.py`)| internal model routing                  |
| replay harness used by CI                | regression dashboards                    |
| telemetry, alerts, governance tooling    |                                          |

The private bundle registers itself under the `codemod_gateway.providers` entry point
and is selected with `CODEMOD_PROVIDER_BUNDLE=internal`. Without it everything runs
against the reference bundle (simple prompt + an offline demo model), which is what
CI and local dev use.

Keeping prompts and the harness locked down during the first phase was mostly about
blast radius: teams consumed a clean API, and we could change prompts and harness
logic without breaking anyone. See [docs/architecture.md](docs/architecture.md).

## The incident that shaped this

Two weeks into the pilot a prompt update (internal v4) started producing JSON that
*looked* right but wasn't: invented fields, `files` instead of `changes`, duplicate
keys, `"action": "update"`. Back then outputs were only checked with `json.loads`, so
28 of them reached developers in one week.

What we did:

- pinned the prompt back to v3 (`prompt.pinned_version` in config, service refuses to
  start if the bundle doesn't have that version);
- wrote `guardrails/schema_parser.py`, a dedicated parser that refuses to guess;
- made schema validation mandatory and permanent, outside the model layer;
- added every bad output we captured to `eval/fixtures/inc-0001-replay.jsonl`.

Full write-up: [docs/incidents/INC-0001-json-schema-hallucination.md](docs/incidents/INC-0001-json-schema-hallucination.md)

## Results

Numbers below come from the synthetic dataset in `data/simulated/` (real pilot data
can't be published). The outputs are fake, but each one is run through the actual
guardrail pipeline, so the malformed counts are what this code really does.

| Week | Validation | Devs | Requests | Malformed returned | PRs/dev/week |
|------|------------|-----:|---------:|-------------------:|-------------:|
| W32  | shadow     | 6    | 140      | 1                  | 4.17         |
| W33  | shadow (v4 prompt) | 7 | 170 | **28**             | 4.14         |
| W34  | enforced   | 7    | 160      | 0                  | 4.00         |
| W39  | enforced   | 29   | 780      | **0**              | 4.17         |

Full table: [docs/rollout-report.md](docs/rollout-report.md). Short version: malformed
outputs reaching developers went to zero and stayed there, adoption went from 2 to 6
teams, and velocity didn't move.

## Running it

Needs Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

make test          # pytest
make eval          # schema evaluation gate (same as CI)
make run           # http://localhost:8000/docs
```

Try a request:

```bash
curl -s localhost:8000/v1/migrations:generate \
  -H 'content-type: application/json' -d @examples/request.json | jq
```

By default the demo model is used. To hit a real model set `model.kind: anthropic`
in `config/gateway.yaml` and export `ANTHROPIC_API_KEY`.

### Endpoints

| Method | Path                       | What                                        |
|--------|----------------------------|---------------------------------------------|
| POST   | `/v1/migrations:generate`  | generate a validated change set             |
| GET    | `/v1/contract`             | the JSON Schema responses are checked against |
| GET    | `/v1/metrics?team=`        | counters used for reporting / exceptions    |
| GET    | `/v1/health`               | pinned prompt version, bundle, model        |

## Rollout and governance

- **Small pilot first.** Two teams in week 1, gated by `pilot.teams`. Expansion only
  after a week of zero malformed outputs returned. Keeping the groups small and
  showing the numbers every week avoided most of the pushback we expected.
- **Exceptions.** Teams that needed more than the clean API filed a request
  (issue template in `.github/ISSUE_TEMPLATE`). Requests are checked against that
  team's pilot data, security risk, and whether they'd need to touch the harness or
  prompts (they can't). `codemod-review-exception` does the mechanical part.
  Process: [docs/governance/exception-process.md](docs/governance/exception-process.md)
- **CI.** Every PR runs tests, lint and the schema evaluation gate. A fixture that
  should be rejected but gets accepted fails the build.
- **Alerts.** First time a new error code shows up for a prompt version, and when the
  rolling malformed rate goes over 2%. Webhook URL comes from `CODEMOD_ALERT_WEBHOOK`.

Ownership of the parser and the harness/integration boundary is described in
[docs/ownership.md](docs/ownership.md).

## Layout

```
src/codemod_gateway/
  api/          FastAPI app
  core/         config + generation service
  guardrails/   parser, schema validator, policy  (no model imports allowed)
  providers/    contracts, reference bundle, anthropic client, loader
  telemetry/    events, metrics, alerts
  governance/   exception requests and grants
  reporting.py  weekly rollout report
config/         gateway.yaml, exceptions.yaml
eval/fixtures/  replay corpus for the CI gate
tools/          simulate_pilot.py
docs/           architecture, incident, governance, report
```

## License

MIT
