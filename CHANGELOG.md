# Changelog

## 1.0.0

- Exception review CLI and grants in `config/exceptions.yaml`
- Weekly rollout report
- Alerts: `new_edge_case`, `malformed_rate_breach`, webhook notifier

## 0.3.0

- Parser no longer falls back to nested objects when the outer one is truncated
- Retry once on guardrail failure, log every attempt (`retried` outcome)

## 0.2.0 (INC-0001)

- Prompt version pinned in config, service fails fast on unknown version
- New `schema_parser` (dup keys, NaN, ambiguous output)
- Strict `change_set.v1` schema enforced outside the model layer
- Replay corpus + CI evaluation gate

## 0.1.0

- Pilot gateway: API, reference provider bundle, policy checks, shadow validation
