"""Alerting for edge case failures.

new_edge_case: first time we see an error code for a given prompt version.
    New failure shapes are what bit us in INC-0001, so these always page.
malformed_rate_breach: rolling malformed rate over the last N attempts goes
    above the threshold. Has a cooldown so we don't spam the channel.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import httpx

from codemod_gateway.telemetry.events import GenerationEvent
from codemod_gateway.telemetry.metrics import MALFORMED_CODES

log = logging.getLogger("codemod_gateway.alerts")


@dataclass(frozen=True)
class Alert:
    rule: str
    severity: str
    message: str
    context: dict[str, object] = field(default_factory=dict)


Notifier = Callable[[Alert], None]


def log_notifier(alert: Alert) -> None:
    log.error("ALERT [%s/%s] %s %s", alert.severity, alert.rule, alert.message, alert.context)


class WebhookNotifier:
    """Slack-style incoming webhook. Best effort, never raises."""

    def __init__(self, url: str, timeout: float = 3.0) -> None:
        self.url = url
        self.timeout = timeout

    def __call__(self, alert: Alert) -> None:
        try:
            httpx.post(
                self.url,
                json={
                    "text": f"[{alert.severity.upper()}] {alert.rule}: {alert.message}",
                    "context": alert.context,
                },
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:  # alerting must not break the request path
            log.warning("webhook notifier failed: %s", exc)


class AlertManager:
    def __init__(
        self,
        notifiers: Iterable[Notifier] = (log_notifier,),
        window: int = 50,
        max_malformed_rate: float = 0.02,
        min_samples: int = 20,
        cooldown_s: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.notifiers = list(notifiers)
        self.window: deque[bool] = deque(maxlen=window)
        self.max_malformed_rate = max_malformed_rate
        self.min_samples = min_samples
        self.cooldown_s = cooldown_s
        self._clock = clock
        self._seen: set[tuple[str, str]] = set()
        self._last_breach: float | None = None
        self.fired: list[Alert] = []

    def _fire(self, alert: Alert) -> None:
        self.fired.append(alert)
        for notify in self.notifiers:
            notify(alert)

    def observe(self, event: GenerationEvent) -> None:
        if event.outcome == "blocked_pilot":
            return
        malformed = bool(event.error_code and event.error_code in MALFORMED_CODES)
        self.window.append(malformed)

        if event.error_code:
            key = (event.prompt_version, event.error_code)
            if key not in self._seen:
                self._seen.add(key)
                self._fire(
                    Alert(
                        rule="new_edge_case",
                        severity="warning",
                        message=f"first occurrence of {event.error_code!r} "
                        f"on prompt {event.prompt_version}",
                        context={"request_id": event.request_id, "team": event.team},
                    )
                )

        if len(self.window) >= self.min_samples:
            rate = sum(self.window) / len(self.window)
            now = self._clock()
            cooling = self._last_breach is not None and now - self._last_breach < self.cooldown_s
            if rate > self.max_malformed_rate and not cooling:
                self._last_breach = now
                self._fire(
                    Alert(
                        rule="malformed_rate_breach",
                        severity="critical",
                        message=f"raw malformed rate {rate:.1%} over last {len(self.window)} "
                        f"requests exceeds {self.max_malformed_rate:.1%}",
                        context={"prompt_version": event.prompt_version},
                    )
                )
