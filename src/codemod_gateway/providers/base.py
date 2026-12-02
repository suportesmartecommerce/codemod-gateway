"""Contracts for the pluggable parts: prompts, model, eval harness.

The real implementations live in the private codemod_gateway_internal package
and are loaded through the ``codemod_gateway.providers`` entry point. This
file is all the public code knows about them.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

if TYPE_CHECKING:
    from codemod_gateway.guardrails import GuardrailPipeline


@dataclass(frozen=True)
class MigrationTask:
    team: str
    developer: str
    source_path: str
    source_code: str
    source_stack: str
    target_stack: str
    instructions: str = ""


@dataclass(frozen=True)
class RenderedPrompt:
    version: str
    system: str
    user: str


@runtime_checkable
class ModelClient(Protocol):
    name: str

    def complete(self, prompt: RenderedPrompt) -> str:
        ...  # raw text, untrusted


@runtime_checkable
class PromptProvider(Protocol):
    def versions(self) -> list[str]: ...

    def render(self, task: MigrationTask, version: str) -> RenderedPrompt: ...


Expectation = Literal["accept", "reject"]


@dataclass(frozen=True)
class EvalCase:
    id: str
    raw_output: str
    expect: Expectation
    expect_code: str | None = None
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvalResult:
    case_id: str
    expected: Expectation
    actual: Expectation
    code: str | None
    passed: bool
    detail: str = ""


@dataclass
class EvalReport:
    harness: str
    results: list[EvalResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def leaked(self) -> list[EvalResult]:
        # malformed samples that got through. must be empty
        return [r for r in self.results if r.expected == "reject" and r.actual == "accept"]

    @property
    def false_rejects(self) -> list[EvalResult]:
        return [r for r in self.results if r.expected == "accept" and r.actual == "reject"]

    @property
    def wrong_code(self) -> list[EvalResult]:
        return [
            r for r in self.results
            if r.expected == r.actual == "reject" and not r.passed
        ]

    @property
    def ok(self) -> bool:
        return all(r.passed for r in self.results)


@runtime_checkable
class EvaluationHarness(Protocol):
    name: str

    def load_cases(self) -> Iterable[EvalCase]: ...

    def run(self, pipeline: GuardrailPipeline, cases: Iterable[EvalCase]) -> EvalReport: ...


@runtime_checkable
class ProviderBundle(Protocol):
    name: str

    def prompts(self) -> PromptProvider: ...

    def harness(self) -> EvaluationHarness: ...

    def model(self, settings: dict[str, object]) -> ModelClient: ...
