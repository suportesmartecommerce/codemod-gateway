"""Generation events, one JSON line per attempt."""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

# accepted      -> output passed the guardrails and was returned
# retried       -> an attempt failed the guardrails; another attempt follows
# rejected      -> final attempt failed; caller got a 422, never the output
# model_error   -> vendor/network failure
# blocked_pilot -> team not enrolled in the pilot
Outcome = Literal["accepted", "retried", "rejected", "model_error", "blocked_pilot"]

log = logging.getLogger("codemod_gateway.events")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class GenerationEvent:
    request_id: str
    team: str
    developer: str
    prompt_version: str
    model: str
    outcome: Outcome
    attempts: int
    latency_ms: float
    error_code: str | None = None
    extraction: str | None = None
    # False only for shadow mode (pilot weeks 1-2): output went to the dev
    # first and was validated afterwards
    validated: bool = True
    ts: str = field(default_factory=_now)

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @classmethod
    def from_dict(cls, row: dict) -> GenerationEvent:
        return cls(**{k: row.get(k) for k in cls.__dataclass_fields__ if k in row})


class EventSink:
    """Appends to a JSONL file and keeps the last N in memory for /v1/metrics."""

    def __init__(self, path: Path | None = None, buffer_size: int = 10_000) -> None:
        self.path = path
        self._buffer: list[GenerationEvent] = []
        self._buffer_size = buffer_size
        self._lock = threading.Lock()
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event: GenerationEvent) -> None:
        with self._lock:
            self._buffer.append(event)
            if len(self._buffer) > self._buffer_size:
                self._buffer = self._buffer[-self._buffer_size :]
            if self.path is not None:
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(event.to_json() + "\n")
        level = logging.INFO if event.outcome == "accepted" else logging.WARNING
        log.log(level, "generation %s", event.to_json())

    def snapshot(self) -> list[GenerationEvent]:
        with self._lock:
            return list(self._buffer)


def read_events(path: Path) -> list[GenerationEvent]:
    return [
        GenerationEvent.from_dict(json.loads(line))
        for line in path.read_text("utf-8").splitlines()
        if line.strip()
    ]
