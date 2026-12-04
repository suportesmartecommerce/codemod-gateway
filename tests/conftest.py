import json
from pathlib import Path

import pytest

from codemod_gateway.core.config import PilotSettings, Settings
from codemod_gateway.core.service import GenerationService
from codemod_gateway.providers.base import MigrationTask
from codemod_gateway.providers.reference import ReferencePromptProvider, ScriptedModel
from codemod_gateway.telemetry.alerts import AlertManager
from codemod_gateway.telemetry.events import EventSink

ROOT = Path(__file__).resolve().parents[1]


def valid_output(path="src/billing/invoice.py", **extra):
    body = {
        "schema_version": "1.0",
        "summary": "Port invoice module",
        "changes": [{"path": path, "action": "modify", "content": "x = 1\n"}],
    }
    body.update(extra)
    return json.dumps(body)


@pytest.fixture
def task():
    return MigrationTask(
        team="payments-platform",
        developer="j.souza",
        source_path="src/billing/invoice.py",
        source_code="print 'hi'",
        source_stack="python2.7",
        target_stack="python3.12",
    )


@pytest.fixture
def make_service():
    def _make(outputs, teams=("payments-platform",), grants=None, max_attempts=2):
        settings = Settings(
            pilot=PilotSettings(enabled=True, teams=tuple(teams)),
            max_attempts=max_attempts,
        )
        return GenerationService(
            settings,
            model=ScriptedModel(outputs),
            prompts=ReferencePromptProvider(),
            sink=EventSink(),
            alerts=AlertManager(notifiers=[]),
            grants=grants or {},
        )

    return _make
