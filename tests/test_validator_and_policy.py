import json

import pytest

from codemod_gateway.guardrails import (
    GuardrailPipeline,
    PolicyConfig,
    PolicyEngine,
    PolicyViolationError,
    SchemaValidator,
    SchemaViolationError,
)
from tests.conftest import valid_output


def payload(**kw):
    return json.loads(valid_output(**kw))


def test_valid_payload_passes():
    SchemaValidator().validate(payload())


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.update(explanation="extra field"),
        lambda p: p.pop("changes"),
        lambda p: p.update(schema_version="2.0"),
        lambda p: p["changes"][0].update(action="update"),
        lambda p: p.update(confidence="high"),
    ],
)
def test_schema_rejects_hallucinated_shapes(mutate):
    p = payload()
    mutate(p)
    with pytest.raises(SchemaViolationError) as exc:
        SchemaValidator().validate(p)
    assert exc.value.violations


def test_policy_blocks_protected_paths():
    with pytest.raises(PolicyViolationError) as exc:
        PolicyEngine().check(payload(path="infra/main.tf"))
    assert "protected area" in exc.value.violations[0]


def test_policy_blocks_traversal():
    with pytest.raises(PolicyViolationError):
        PolicyEngine().check(payload(path="src/../deploy/x.yaml"))


def test_policy_blocks_secrets():
    p = payload()
    p["changes"][0]["content"] = "token = 'ghp_" + "a" * 36 + "'"
    with pytest.raises(PolicyViolationError):
        PolicyEngine().check(p)


def test_overrides_only_accept_known_keys():
    cfg = PolicyConfig().with_overrides({"max_changes": 40})
    assert cfg.max_changes == 40
    with pytest.raises(ValueError):
        PolicyConfig().with_overrides({"scan_for_secrets": False})


def test_pipeline_end_to_end():
    out = GuardrailPipeline().run("```json\n" + valid_output() + "\n```")
    assert out.extraction == "fenced"
