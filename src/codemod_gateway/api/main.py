"""ASGI entry point: ``uvicorn codemod_gateway.api.main:app``."""

from codemod_gateway.api.app import create_app

app = create_app()
