"""HTTP API used by the pilot teams.

No endpoint returns prompt text, accepts a custom prompt or returns output
that didn't pass the guardrails. Keep it that way.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from codemod_gateway import __version__
from codemod_gateway.api.schemas import ErrorResponse, GenerationResponse, MigrationRequest
from codemod_gateway.core.config import load_settings
from codemod_gateway.core.service import (
    GenerationFailedError,
    GenerationService,
    NotInPilotError,
)
from codemod_gateway.guardrails.validator import load_schema
from codemod_gateway.providers.base import MigrationTask
from codemod_gateway.telemetry.metrics import summarize


def create_app(service: GenerationService | None = None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    svc = service or GenerationService.from_settings(load_settings())

    app = FastAPI(
        title="codemod-gateway",
        version=__version__,
        description="Schema-validated, policy-guarded code generation for codebase migrations.",
    )
    app.state.service = svc

    @app.get("/v1/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "version": __version__,
            "provider_bundle": svc.settings.provider_bundle,
            "model": svc.model.name,
            "pinned_prompt_version": svc.settings.pinned_prompt_version,
            "pilot_enabled": svc.settings.pilot.enabled,
        }

    @app.get("/v1/contract")
    def contract() -> dict[str, object]:
        return load_schema()

    @app.get("/v1/metrics")
    def metrics(team: str | None = Query(default=None)) -> dict[str, object]:
        return summarize(svc.sink.snapshot(), team=team).as_dict()

    @app.post(
        "/v1/migrations:generate",
        response_model=GenerationResponse,
        responses={403: {"model": ErrorResponse}, 422: {"model": ErrorResponse},
                   502: {"model": ErrorResponse}},
    )
    def generate(req: MigrationRequest):
        task = MigrationTask(**req.model_dump())
        try:
            result = svc.generate(task)
        except NotInPilotError as exc:
            return JSONResponse(
                status_code=403,
                content=ErrorResponse(error="not_in_pilot", detail=str(exc)).model_dump(),
            )
        except GenerationFailedError as exc:
            status = 502 if exc.code == "model_error" else 422
            return JSONResponse(
                status_code=status,
                content=ErrorResponse(
                    request_id=exc.request_id,
                    error=exc.code,
                    detail=exc.detail,
                    violations=exc.violations,
                ).model_dump(),
            )
        return GenerationResponse(
            request_id=result.request_id,
            prompt_version=result.prompt_version,
            model=result.model,
            attempts=result.attempts,
            result=result.payload,
        )

    return app
