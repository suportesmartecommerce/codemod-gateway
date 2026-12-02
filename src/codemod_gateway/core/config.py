"""Settings, loaded from config/gateway.yaml (or $CODEMOD_GATEWAY_CONFIG)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from codemod_gateway.guardrails.policy import PolicyConfig

DEFAULT_CONFIG = Path("config/gateway.yaml")


@dataclass(frozen=True)
class PilotSettings:
    enabled: bool = True
    teams: tuple[str, ...] = ()

    def allows(self, team: str) -> bool:
        return not self.enabled or team in self.teams


@dataclass(frozen=True)
class AlertSettings:
    window: int = 50
    max_malformed_rate: float = 0.02
    min_samples: int = 20
    cooldown_s: float = 300.0
    webhook_url_env: str = "CODEMOD_ALERT_WEBHOOK"


@dataclass(frozen=True)
class Settings:
    provider_bundle: str = "reference"
    model: dict[str, Any] = field(default_factory=lambda: {"kind": "demo"})
    pinned_prompt_version: str = "ref-1"
    pin_reason: str = ""
    max_attempts: int = 2
    pilot: PilotSettings = field(default_factory=PilotSettings)
    policy: PolicyConfig = field(default_factory=PolicyConfig)
    alerts: AlertSettings = field(default_factory=AlertSettings)
    events_path: Path | None = None
    exceptions_path: Path = Path("config/exceptions.yaml")


def _policy(raw: dict[str, Any]) -> PolicyConfig:
    return PolicyConfig(
        **{k: tuple(v) if isinstance(v, list) else v for k, v in raw.items()}
    )


def load_settings(path: Path | None = None) -> Settings:
    path = path or Path(os.environ.get("CODEMOD_GATEWAY_CONFIG", DEFAULT_CONFIG))
    raw = yaml.safe_load(path.read_text("utf-8")) or {}
    prompt = raw.get("prompt", {})
    pilot = raw.get("pilot", {})
    telemetry = raw.get("telemetry", {})
    events = telemetry.get("events_path")
    return Settings(
        provider_bundle=os.environ.get(
            "CODEMOD_PROVIDER_BUNDLE", raw.get("provider_bundle", "reference")
        ),
        model=raw.get("model", {"kind": "demo"}),
        pinned_prompt_version=prompt.get("pinned_version", "ref-1"),
        pin_reason=prompt.get("pin_reason", ""),
        max_attempts=int(raw.get("generation", {}).get("max_attempts", 2)),
        pilot=PilotSettings(
            enabled=bool(pilot.get("enabled", True)), teams=tuple(pilot.get("teams", []))
        ),
        policy=_policy(raw.get("policy", {})),
        alerts=AlertSettings(**raw.get("alerts", {})),
        events_path=Path(events) if events else None,
        exceptions_path=Path(raw.get("exceptions_path", "config/exceptions.yaml")),
    )
