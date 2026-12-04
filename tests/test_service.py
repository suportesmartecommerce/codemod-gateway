from datetime import date

import pytest

from codemod_gateway.core.config import Settings
from codemod_gateway.core.service import (
    GenerationFailedError,
    GenerationService,
    NotInPilotError,
)
from codemod_gateway.governance.exceptions import Grant
from codemod_gateway.providers.reference import ReferencePromptProvider, ScriptedModel
from codemod_gateway.telemetry.metrics import summarize
from tests.conftest import valid_output


def test_happy_path(make_service, task):
    svc = make_service([valid_output()])
    result = svc.generate(task)
    assert result.attempts == 1
    assert result.prompt_version == "ref-1"
    [event] = svc.sink.snapshot()
    assert event.outcome == "accepted"


def test_team_outside_pilot_is_blocked(make_service, task):
    svc = make_service([valid_output()], teams=("someone-else",))
    with pytest.raises(NotInPilotError):
        svc.generate(task)
    assert svc.sink.snapshot()[0].outcome == "blocked_pilot"


def test_retry_after_malformed_output(make_service, task):
    svc = make_service(['{"summary": "oops"}', valid_output()])
    result = svc.generate(task)
    assert result.attempts == 2
    outcomes = [e.outcome for e in svc.sink.snapshot()]
    assert outcomes == ["retried", "accepted"]


def test_malformed_output_never_returned(make_service, task):
    svc = make_service(["not json at all"])
    with pytest.raises(GenerationFailedError) as exc:
        svc.generate(task)
    assert exc.value.code == "not_json"
    s = summarize(svc.sink.snapshot())
    assert s.accepted == 0
    assert s.malformed_returned == 0
    assert s.malformed_caught == 2


def test_unknown_pinned_version_fails_fast():
    with pytest.raises(RuntimeError, match="pinned prompt version"):
        GenerationService(
            Settings(pinned_prompt_version="v99"),
            model=ScriptedModel(["{}"]),
            prompts=ReferencePromptProvider(),
        )


def test_grant_overrides_apply_only_to_that_team(make_service, task):
    out = valid_output(path="jobs/reconcile.py")
    grant = Grant("EXC-1", "payments-platform", {"allowed_path_prefixes": ["src/", "jobs/"]},
                  expires=date(2099, 1, 1), approved_by="x")
    assert make_service([out], grants={"payments-platform": grant}).generate(task)
    with pytest.raises(GenerationFailedError):
        make_service([out]).generate(task)
