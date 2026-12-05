import json

from codemod_gateway.cli import eval_gate_main
from codemod_gateway.guardrails import GuardrailPipeline
from codemod_gateway.providers.reference import ReplayHarness
from tests.conftest import ROOT


def test_repo_corpus_passes(monkeypatch):
    monkeypatch.chdir(ROOT)
    assert eval_gate_main([]) == 0


def test_gate_fails_if_malformed_output_leaks(tmp_path):
    # a case we *claim* should be rejected but is actually valid -> counts as a leak
    row = {"id": "leak", "expect": "reject",
           "raw_output": json.dumps({"schema_version": "1.0", "summary": "s",
                                     "changes": [{"path": "src/a.py", "action": "modify",
                                                  "content": ""}]})}
    (tmp_path / "x.jsonl").write_text(json.dumps(row) + "\n")
    harness = ReplayHarness(tmp_path)
    report = harness.run(GuardrailPipeline(), harness.load_cases())
    assert len(report.leaked) == 1
    assert not report.ok
