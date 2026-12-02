"""The only place that talks to the model.

pilot gate -> pinned prompt -> model -> guardrails -> events/alerts

Output goes back to the caller only if it passed the guardrails. There is
deliberately no flag to skip them.
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any

from codemod_gateway.core.config import Settings
from codemod_gateway.governance.exceptions import Grant, load_grants
from codemod_gateway.guardrails import GuardrailError, GuardrailPipeline, PolicyEngine
from codemod_gateway.providers.base import MigrationTask, ModelClient, PromptProvider
from codemod_gateway.providers.loader import load_bundle
from codemod_gateway.telemetry.alerts import AlertManager, WebhookNotifier, log_notifier
from codemod_gateway.telemetry.events import EventSink, GenerationEvent

log = logging.getLogger("codemod_gateway.service")


class NotInPilotError(Exception):
    def __init__(self, team: str) -> None:
        super().__init__(f"team {team!r} is not enrolled in the code generation pilot")
        self.team = team


class GenerationFailedError(Exception):
    def __init__(self, request_id, code, detail, attempts, violations=None):
        super().__init__(f"{code}: {detail}")
        self.request_id = request_id
        self.code = code
        self.detail = detail
        self.attempts = attempts
        self.violations = violations or []


@dataclass(frozen=True)
class GenerationResult:
    request_id: str
    prompt_version: str
    model: str
    attempts: int
    extraction: str
    payload: dict[str, Any]


class GenerationService:
    def __init__(
        self,
        settings: Settings,
        model: ModelClient,
        prompts: PromptProvider,
        pipeline: GuardrailPipeline | None = None,
        sink: EventSink | None = None,
        alerts: AlertManager | None = None,
        grants: dict[str, Grant] | None = None,
    ) -> None:
        if settings.pinned_prompt_version not in prompts.versions():
            raise RuntimeError(
                f"pinned prompt version {settings.pinned_prompt_version!r} not provided by "
                f"bundle; available: {prompts.versions()}"
            )
        self.settings = settings
        self.model = model
        self.prompts = prompts
        self.pipeline = pipeline or GuardrailPipeline(policy=PolicyEngine(settings.policy))
        self.sink = sink or EventSink(settings.events_path)
        self.alerts = alerts or AlertManager()
        self.grants = grants if grants is not None else {}

    @classmethod
    def from_settings(cls, settings: Settings) -> GenerationService:
        bundle = load_bundle(settings.provider_bundle)
        notifiers: list[Any] = [log_notifier]
        webhook = os.environ.get(settings.alerts.webhook_url_env)
        if webhook:
            notifiers.append(WebhookNotifier(webhook))
        a = settings.alerts
        return cls(
            settings=settings,
            model=bundle.model(settings.model),
            prompts=bundle.prompts(),
            alerts=AlertManager(
                notifiers,
                window=a.window,
                max_malformed_rate=a.max_malformed_rate,
                min_samples=a.min_samples,
                cooldown_s=a.cooldown_s,
            ),
            grants=load_grants(settings.exceptions_path),
        )

    # ------------------------------------------------------------------ helpers

    def _emit(self, event: GenerationEvent) -> None:
        self.sink.emit(event)
        self.alerts.observe(event)

    def _policy_for(self, team: str):
        grant = self.grants.get(team)
        if grant is None:
            return self.settings.policy
        return self.settings.policy.with_overrides(grant.overrides)

    # ------------------------------------------------------------------ main path

    def generate(self, task: MigrationTask) -> GenerationResult:
        request_id = uuid.uuid4().hex[:16]
        version = self.settings.pinned_prompt_version
        start = time.perf_counter()

        def event(**kw: Any) -> GenerationEvent:
            return GenerationEvent(
                request_id=request_id,
                team=task.team,
                developer=task.developer,
                prompt_version=version,
                model=self.model.name,
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                **kw,
            )

        if not self.settings.pilot.allows(task.team):
            self._emit(event(outcome="blocked_pilot", attempts=0))
            raise NotInPilotError(task.team)

        prompt = self.prompts.render(task, version)
        policy = self._policy_for(task.team)
        last: GuardrailError | None = None

        for attempt in range(1, self.settings.max_attempts + 1):
            try:
                raw = self.model.complete(prompt)
            except Exception as exc:  # vendor / network, we don't retry these
                log.exception("model call failed")
                self._emit(event(outcome="model_error", attempts=attempt, error_code="model_error"))
                raise GenerationFailedError(request_id, "model_error", str(exc), attempt) from exc
            try:
                guarded = self.pipeline.run(raw, policy)
            except GuardrailError as exc:
                last = exc
                # log every failed attempt, even if the retry works. otherwise
                # we never see the edge cases
                final = attempt == self.settings.max_attempts
                self._emit(
                    event(
                        outcome="rejected" if final else "retried",
                        attempts=attempt,
                        error_code=str(exc.code),
                    )
                )
                continue
            self._emit(event(outcome="accepted", attempts=attempt, extraction=guarded.extraction))
            return GenerationResult(
                request_id=request_id,
                prompt_version=version,
                model=self.model.name,
                attempts=attempt,
                extraction=guarded.extraction,
                payload=guarded.payload,
            )

        assert last is not None
        raise GenerationFailedError(
            request_id, str(last.code), last.detail, self.settings.max_attempts, last.violations
        )
