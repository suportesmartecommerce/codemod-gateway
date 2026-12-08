# Ownership

| Area | Owner | Notes |
|------|-------|-------|
| `guardrails/` (parser, validator, policy) | Allan | I designed the split between the harness and the team integration points, so changes here go through me |
| `schemas/` | Allan | Schema changes need a version bump and a migration note |
| `providers/base.py` contracts | Allan | Breaking these breaks the internal bundle |
| Internal prompt templates | platform-ai (private repo) | |
| Internal evaluation harness | platform-ai (private repo) | |
| Alert routing | on-call rotation | webhook configured per environment |

## Why the parser has a single owner

The parser sits exactly on the boundary between what the model produces and what
teams consume. Every team integration point and the evaluation harness depend on its
behaviour. When it was a shared helper, three people had changed it in the same month
in slightly different directions. Giving it an owner and a CODEOWNERS rule made that
stop.

## On-call expectations

- `new_edge_case` alert: look at the request id, add the sample to `eval/fixtures/`
  within a day whether the guardrails caught it or not.
- `malformed_rate_breach`: check if a prompt or model change went out. First move is
  to pin back, then investigate.
