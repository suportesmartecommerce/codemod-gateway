from datetime import date

from codemod_gateway.governance.exceptions import ExceptionRequest, load_grants, review
from codemod_gateway.telemetry.metrics import MetricsSummary
from tests.conftest import ROOT


def stable(requests=500):
    return MetricsSummary(requests=requests, accepted=requests, attempts=requests)


def req(**kw):
    base = dict(id="EXC-9", team="checkout-web", requested_by="x", capability="policy_override",
                use_case="templates", overrides={"allowed_path_prefixes": ["src/", "web/"]})
    base.update(kw)
    return ExceptionRequest(**base)


def test_approved_when_all_checks_pass():
    d = review(req(), stable(), today=date(2026, 12, 1))
    assert d.approved
    assert d.expires == date(2027, 3, 1)


def test_rejected_without_enough_pilot_data():
    d = review(req(), stable(requests=30))
    assert not d.approved
    assert not d.checks[0].passed


def test_harness_access_is_never_granted():
    d = review(req(capability="harness_access", overrides={}), stable())
    assert not d.approved
    assert d.checks[2].name == "harness_isolation" and not d.checks[2].passed


def test_protected_prefix_is_security_failure():
    d = review(req(overrides={"allowed_path_prefixes": ["infra/"]}), stable())
    assert not d.checks[1].passed


def test_example_request_file_parses():
    r = ExceptionRequest.from_yaml(ROOT / "examples/exception-request.yaml")
    assert r.capability == "policy_override"


def test_expired_grants_are_ignored(tmp_path):
    f = tmp_path / "g.yaml"
    f.write_text(
        "grants:\n"
        "  - {id: A, team: a, approved_by: x, expires: 2026-01-01}\n"
        "  - {id: B, team: b, approved_by: x, expires: 2027-01-01}\n"
    )
    assert list(load_grants(f, today=date(2026, 6, 1))) == ["b"]
