"""Request / response bodies."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MigrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$")
    developer: str = Field(min_length=1, max_length=128)
    source_path: str = Field(min_length=1, max_length=255)
    source_code: str = Field(min_length=1, max_length=100_000)
    source_stack: str = Field(min_length=1, max_length=64, examples=["python2.7/flask"])
    target_stack: str = Field(min_length=1, max_length=64, examples=["python3.12/fastapi"])
    instructions: str = Field(default="", max_length=4_000)


class GenerationResponse(BaseModel):
    request_id: str
    prompt_version: str
    model: str
    attempts: int
    result: dict[str, Any]


class ErrorResponse(BaseModel):
    request_id: str | None = None
    error: str
    detail: str
    violations: list[str] = []
