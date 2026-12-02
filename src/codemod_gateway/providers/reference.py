"""Reference bundle: enough to run and test the gateway without the
internal package. Prompt is intentionally basic.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Iterator
from itertools import cycle
from pathlib import Path

from codemod_gateway.guardrails import GuardrailError, GuardrailPipeline
from codemod_gateway.providers.base import (
    EvalCase,
    EvalReport,
    EvalResult,
    MigrationTask,
    ModelClient,
    RenderedPrompt,
)

_REFERENCE_SYSTEM = (
    "You are a code migration assistant. Respond with a single JSON object that "
    "matches the ChangeSet v1 contract and nothing else."
)


class ReferencePromptProvider:
    _VERSIONS = ("ref-1",)

    def versions(self) -> list[str]:
        return list(self._VERSIONS)

    def render(self, task: MigrationTask, version: str) -> RenderedPrompt:
        if version not in self._VERSIONS:
            raise KeyError(f"unknown prompt version {version!r}; available: {self._VERSIONS}")
        user = (
            f"Migrate `{task.source_path}` from {task.source_stack} to {task.target_stack}.\n"
            f"Extra instructions: {task.instructions or 'none'}\n\n"
            f"--- SOURCE ---\n{task.source_code}\n--- END SOURCE ---"
        )
        return RenderedPrompt(version=version, system=_REFERENCE_SYSTEM, user=user)


class DemoModel:
    """Fake model for local runs. Always returns a valid change set."""

    name = "demo-offline"

    def complete(self, prompt: RenderedPrompt) -> str:
        path = "src/migrated/module.py"
        for line in prompt.user.splitlines():
            if line.startswith("Migrate `"):
                path = line.split("`")[1]
                break
        body = {
            "schema_version": "1.0",
            "summary": f"Demo migration of {path} (offline model, prompt {prompt.version}).",
            "changes": [
                {
                    "path": path,
                    "action": "modify",
                    "language": "python",
                    "content": "# migrated by demo model\n",
                }
            ],
            "test_plan": "Run the existing unit tests for the module.",
            "confidence": 0.5,
        }
        return json.dumps(body)


class ScriptedModel:
    """Returns the given outputs in order (cycling). For tests."""

    name = "scripted"

    def __init__(self, outputs: Iterable[str]) -> None:
        self._outputs: Iterator[str] = cycle(list(outputs))

    def complete(self, prompt: RenderedPrompt) -> str:
        return next(self._outputs)


DEFAULT_FIXTURE_DIR = Path(os.environ.get("CODEMOD_EVAL_FIXTURES", "eval/fixtures"))


class ReplayHarness:
    """Runs recorded outputs from eval/fixtures/*.jsonl through the pipeline.

    This is what CI runs. The internal harness also does live runs against
    the pinned prompt; that part isn't public.
    """

    name = "replay"

    def __init__(self, fixture_dir: Path | None = None) -> None:
        self.fixture_dir = fixture_dir or DEFAULT_FIXTURE_DIR

    def load_cases(self) -> list[EvalCase]:
        cases: list[EvalCase] = []
        for file in sorted(self.fixture_dir.glob("*.jsonl")):
            for n, line in enumerate(file.read_text("utf-8").splitlines(), start=1):
                if not line.strip():
                    continue
                row = json.loads(line)
                cases.append(
                    EvalCase(
                        id=row.get("id") or f"{file.stem}:{n}",
                        raw_output=row["raw_output"],
                        expect=row["expect"],
                        expect_code=row.get("expect_code"),
                        tags=tuple(row.get("tags", [])),
                    )
                )
        return cases

    def run(self, pipeline: GuardrailPipeline, cases: Iterable[EvalCase]) -> EvalReport:
        report = EvalReport(harness=self.name)
        for case in cases:
            try:
                pipeline.run(case.raw_output)
                actual, code, detail = "accept", None, ""
            except GuardrailError as exc:
                actual, code, detail = "reject", str(exc.code), exc.detail
            passed = actual == case.expect and (
                case.expect_code is None or actual == "accept" or code == case.expect_code
            )
            report.results.append(
                EvalResult(case.id, case.expect, actual, code, passed, detail)  # type: ignore[arg-type]
            )
        return report


class ReferenceBundle:
    name = "reference"

    def prompts(self) -> ReferencePromptProvider:
        return ReferencePromptProvider()

    def harness(self) -> ReplayHarness:
        return ReplayHarness()

    def model(self, settings: dict[str, object]) -> ModelClient:
        kind = str(settings.get("kind", "demo"))
        if kind == "demo":
            return DemoModel()
        if kind == "anthropic":
            from codemod_gateway.providers.anthropic import AnthropicModel

            return AnthropicModel(
                model=str(settings.get("name", "claude-sonnet-5-5")),
                max_tokens=int(settings.get("max_tokens", 4096)),  # type: ignore[arg-type]
            )
        raise ValueError(f"unknown model kind {kind!r}")
