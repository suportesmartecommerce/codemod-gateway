# Architecture

## Request path

1. `api/app.py` validates the request body (pydantic, `extra="forbid"`, so nobody can
   sneak in a `prompt_override` field).
2. `core/service.py` checks the pilot allowlist, renders the prompt with the
   **pinned** version and calls the model.
3. The raw text goes into `GuardrailPipeline.run()`:
   - `schema_parser.extract_json` -> exactly one JSON object or an error
   - `SchemaValidator.validate` -> `schemas/change_set.v1.json`
   - `PolicyEngine.check` -> paths, deletes, secrets (+ per-team grants)
4. On failure we retry once with the same prompt. Both attempts are logged.
5. Only a payload that passed all three steps is returned.

There is no code path that returns model output without step 3. If you find one,
that's a bug.

## Why validation lives outside the model layer

Before INC-0001 the "contract" was a paragraph in the prompt. Changing the prompt
changed the contract, and nobody noticed until consumers broke.

Now the contract is a JSON Schema file in the repo, versioned and reviewed like
code. The guardrails package isn't allowed to import anything from `providers/`,
`core/` or `api/` (checked in `tests/test_architecture.py`). The model can be
swapped, the prompt can be rewritten, temperature can change; the validator doesn't
care.

## Public API vs private internals

During the first phase we kept two things locked down:

- **prompt structures**: templates, few-shot examples, version history;
- **evaluation harness**: golden sets from real repos, live regression runs, scoring.

Pilot teams only saw the HTTP API and the schema. That let us change prompts and
harness logic weekly without coordinating with anyone, and it kept people from
building on top of prompt details that we knew would change.

The split is implemented with entry points:

```toml
[project.entry-points."codemod_gateway.providers"]
reference = "codemod_gateway.providers.reference:ReferenceBundle"
# internal = "codemod_gateway_internal.bundle:InternalBundle"   (private package)
```

A bundle implements `ProviderBundle` from `providers/base.py`:

```python
class ProviderBundle(Protocol):
    name: str
    def prompts(self) -> PromptProvider: ...
    def harness(self) -> EvaluationHarness: ...
    def model(self, settings: dict) -> ModelClient: ...
```

The harness receives a `GuardrailPipeline` instance instead of building its own,
so CI and the internal harness test the exact same validation code that runs in
production.

## Prompt pinning

`config/gateway.yaml`:

```yaml
prompt:
  pinned_version: ref-1
  pin_reason: INC-0001
```

The service refuses to start if the bundle doesn't provide the pinned version. Bumping
it is a normal PR, and the PR template asks for a link to a green internal harness run.

## Telemetry

One event per attempt (`telemetry/events.py`), written as JSON lines. Outcomes:

| outcome         | meaning                                                  |
|-----------------|----------------------------------------------------------|
| `accepted`      | passed guardrails, returned to caller                    |
| `retried`       | attempt failed guardrails, another attempt follows       |
| `rejected`      | last attempt failed, caller got 422                      |
| `model_error`   | vendor / network problem                                 |
| `blocked_pilot` | team not enrolled                                        |

`validated: false` only exists in the shadow-mode data from the first two pilot weeks,
when outputs went to developers after a plain `json.loads` and were validated
afterwards. It's how `malformed_returned` can be non-zero in the report for those
weeks and nowhere else.
