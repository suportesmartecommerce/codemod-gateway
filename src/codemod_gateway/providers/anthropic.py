"""Anthropic Messages API client. Plain httpx, no SDK."""

from __future__ import annotations

import os

import httpx

from codemod_gateway.providers.base import RenderedPrompt

API_URL = "https://api.anthropic.com/v1/messages"


class AnthropicModel:
    def __init__(
        self,
        model: str,
        max_tokens: int = 4096,
        api_key: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.name = f"anthropic:{model}"
        self._model = model
        self._max_tokens = max_tokens
        self._api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not self._api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self._client = httpx.Client(timeout=timeout)

    def complete(self, prompt: RenderedPrompt) -> str:
        response = self._client.post(
            API_URL,
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": self._model,
                "max_tokens": self._max_tokens,
                "temperature": 0,
                "system": prompt.system,
                "messages": [{"role": "user", "content": prompt.user}],
            },
        )
        response.raise_for_status()
        blocks = response.json().get("content", [])
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
