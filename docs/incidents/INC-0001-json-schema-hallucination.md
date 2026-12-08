# INC-0001: prompt v4 produced malformed change sets

- **Severity:** SEV-3 (no production impact, broken migration PRs in two teams)
- **Duration:** ~5 working days from rollout to full mitigation
- **Owner:** Allan

## Summary

We shipped prompt v4 to make summaries shorter and to ask the model for an optional
diff alongside the file content. Within a day, outputs started to drift from the
contract. Since validation at the time was a `json.loads` plus a couple of `if key
in data` checks in the client script, most of the bad outputs got through.

## What the bad outputs looked like

All of these were captured and are now in `eval/fixtures/inc-0001-replay.jsonl`:

- extra top-level fields (`explanation`, `notes`)
- `files` instead of `changes`, `schemaVersion` instead of `schema_version`
- `"action": "update"` (not a valid action)
- a `diff` field inside each change
- duplicate keys, e.g. two `summary` entries; Python keeps the last one silently
- `confidence: "high"`
- `content` as a list of lines

None of these were syntax errors. That's what made it nasty.

## Timeline

| Day | |
|-----|---|
| D0  | v4 rolled out to both pilot teams |
| D1  | first report from checkout-web: codemod runner crashed on a `files` key |
| D2  | second team reports silently wrong summaries (duplicate keys). Started collecting samples |
| D2  | **prompt pinned back to v3** via config. Rollout of new prompt versions frozen |
| D3  | started `schema_parser.py`; JSON Schema with `additionalProperties: false` |
| D4  | parser + validator enforced in the gateway, all captured samples rejected |
| D5  | replay corpus added to CI, alerting on new error codes added |

## Root cause

The contract only existed inside the prompt. v4 changed the prompt wording around the
output format and the model followed the new wording a bit too creatively. Nothing
outside the model checked the shape strictly, so there was nothing to catch it.

## What we changed

1. **Pin the prompt version** in config. Service won't start with an unknown version.
2. **Dedicated parser** (`guardrails/schema_parser.py`). Accepts raw JSON, exactly one
   fenced block, or exactly one object in prose. Rejects duplicate keys, NaN/Infinity,
   multiple candidates and truncated objects. Never asks the model to repair itself.
3. **Strict schema validation outside the model layer**, permanently. Not a feature
   flag. Tested against the existing evaluation harness before we turned it on.
4. **CI gate**: replay corpus runs on every PR. A malformed sample that gets accepted
   fails the build.
5. **Alerts** on the first occurrence of any new error code per prompt version.

## What went well / what didn't

- Pinning was a config change, took minutes. Good.
- We had no corpus of bad outputs before this. We do now and it keeps growing.
- The first parser version had a bug where a truncated object in prose made it pick
  up a nested object instead. Caught by the replay corpus before release, test
  `test_truncated_object_does_not_fall_back_to_nested_one` covers it.

## Follow-ups

- [x] pin prompt version
- [x] parser + strict validation
- [x] CI gate
- [x] alerting
- [ ] v5 prompt: only after two weeks green on the internal harness
