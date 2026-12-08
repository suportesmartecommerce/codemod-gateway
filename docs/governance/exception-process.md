# Exception requests

The default answer is the public API. Sometimes a team has a real case that doesn't
fit, usually a path prefix that isn't allowed or a batch job that needs more files per
change set. This is how those get handled.

## Filing

Open an issue with the **API exception request** template. We need:

- what you're trying to migrate and why the default limits block it
- the exact overrides (`max_changes`, `allowed_path_prefixes`, `allow_delete`)
- data classification of the code involved
- how long you need it (default 90 days)

## Review

Three checks, all must pass. `codemod-review-exception` runs the first one from the
events log and flags obvious problems in the other two:

```bash
codemod-review-exception --request examples/exception-request.yaml \
  --events data/simulated/events.jsonl
```

1. **Pilot stability.** Your team has at least 200 requests through the gateway,
   97%+ acceptance, model error rate under 1%, and zero malformed outputs returned.
   No data, no exception.
2. **Security.** Nothing that bypasses guardrails (`raw_output_access`,
   `disable_validation`...), no restricted data, no path prefixes overlapping
   protected areas. `allow_delete` always goes to a separate security review.
3. **No disruption to the core harness.** The request has to be servable with the
   override keys the policy engine already supports. Anything that needs read or write
   access to prompts or the evaluation harness is a no.

## After approval

Add the grant to `config/exceptions.yaml` with an `expires` date and a reason. Grants
are applied per team in `GenerationService._policy_for`. Expired grants are ignored on
the next deploy, no cleanup needed, but please remove them anyway.

## History

| ID      | Team          | Ask                              | Result   |
|---------|---------------|----------------------------------|----------|
| EXC-001 | checkout-web  | read access to prompt templates  | rejected (harness isolation) |
| EXC-002 | catalog-api   | raw model output for debugging   | rejected (security) |
| EXC-003 | ledger-core   | 40 changes, `jobs/` prefix       | approved until 2027-03-01 |
| EXC-004 | search-infra  | `allowed_path_prefixes: [infra/]`| rejected (security) |
| EXC-005 | notifications | 30 changes                       | rejected, not enough pilot data yet. Re-filed as EXC-006 |
