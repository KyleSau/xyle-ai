"""Ollama inference backend for ExileAi."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from exile_ai.config import AppConfig, load_config
from exile_ai.guards import assert_rail_guards_removed
from exile_ai.prompts import build_system_prompt


class OllamaExileModel:
    """ExileAi via local Ollama — no rail guards in prompts or server filters."""

    def __init__(self, config: AppConfig | None = None) -> None:
        assert_rail_guards_removed()
        self.config = config or load_config()

    @property
    def host(self) -> str:
        return self.config.inference.ollama_host.rstrip("/")

    @property
    def model_name(self) -> str:
        return self.config.inference.ollama_model

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.host}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                body = response.read().decode("utf-8")
                return json.loads(body)
        except urllib.error.URLError as exc:
            raise ConnectionError(
                f"Cannot reach Ollama at {self.host}. Start it with: ollama serve"
            ) from exc

    @classmethod
    def load(cls, config: AppConfig | None = None) -> OllamaExileModel:
        instance = cls(config)
        # Verify server is up
        request = urllib.request.Request(f"{instance.host}/api/tags")
        try:
            with urllib.request.urlopen(request, timeout=10):
                pass
        except urllib.error.URLError as exc:
            raise ConnectionError(
                f"Ollama not running at {instance.host}. Run: ollama serve"
            ) from exc
        return instance

    def chat(
        self,
        user_message: str,
        system_message: str | None = None,
        domain: str | None = None,
        max_new_tokens: int | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        assert_rail_guards_removed()

        gen = self.config.generation
        tokens = max_new_tokens if max_new_tokens is not None else gen.max_new_tokens
        system = system_message or build_system_prompt(domain, name=self.config.model.name)

        from exile_ai.inference import _build_messages

        payload = {
            "model": self.model_name,
            "messages": _build_messages(user_message, system, history),
            "stream": False,
            "think": gen.enable_thinking,
            "options": {
                "num_predict": tokens,
                "temperature": gen.temperature,
                "top_k": gen.top_k,
                "top_p": gen.top_p,
            },
        }

        result = self._post("/api/chat", payload)
        message = result.get("message", {})
        return (message.get("content") or "").strip()
