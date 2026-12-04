from codemod_gateway.telemetry.alerts import AlertManager
from codemod_gateway.telemetry.events import GenerationEvent


def ev(code=None, outcome="accepted", version="ref-1"):
    return GenerationEvent("r", "t", "d", version, "m", outcome, 1, 10.0, error_code=code)


def test_new_edge_case_fires_once_per_version():
    am = AlertManager(notifiers=[])
    am.observe(ev("duplicate_key", "retried"))
    am.observe(ev("duplicate_key", "retried"))
    am.observe(ev("duplicate_key", "retried", version="ref-2"))
    assert [a.rule for a in am.fired] == ["new_edge_case", "new_edge_case"]


def test_rate_breach_with_cooldown():
    now = [0.0]
    am = AlertManager(notifiers=[], window=10, min_samples=10, max_malformed_rate=0.1,
                      cooldown_s=60, clock=lambda: now[0])
    for _ in range(8):
        am.observe(ev())
    for _ in range(4):
        am.observe(ev("schema_violation", "rejected"))
    breaches = [a for a in am.fired if a.rule == "malformed_rate_breach"]
    assert len(breaches) == 1
    now[0] = 120
    am.observe(ev("schema_violation", "rejected"))
    assert len([a for a in am.fired if a.rule == "malformed_rate_breach"]) == 2
