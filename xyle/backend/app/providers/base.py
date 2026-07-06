from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal

import httpx

from app.config import settings
from app.generation.config import XyleGenerationConfig, map_generation_config
from app.generation.metadata import GenerationMetadata, normalize_finish_reason

logger = logging.getLogger("xyle.providers")


@dataclass
class StreamChunk:
    text: str
    kind: Literal["content", "thinking"] = "content"


class ModelProvider:
    name: str = "base"

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.6,
        max_tokens: int | None = None,
        stream: bool = False,
        gen_config: XyleGenerationConfig | None = None,
    ) -> str | AsyncIterator[str]:
        raise NotImplementedError

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        gen_config: XyleGenerationConfig | None = None,
    ) -> tuple[str, GenerationMetadata]:
        """Non-stream completion with finish metadata."""
        raise NotImplementedError


@dataclass
class _StreamState:
    metadata: GenerationMetadata = field(default_factory=GenerationMetadata)


class ExileAiProvider(ModelProvider):
    """
    Exile-ai / Ollama chat API.
    Uses POST /api/chat with structured role messages (native chat, not /api/generate).
    Output token limit mapped to options.num_predict.
    """

    name = "exile-ai"
    supports_native_chat = True

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self._last_stream_state: _StreamState | None = None

    def _build_payload(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None,
        gen_config: XyleGenerationConfig,
    ) -> tuple[dict[str, Any], str]:
        mapped, output_field = map_generation_config(self.name, gen_config)
        options = mapped.get("options", {})
        payload = {
            "model": model or settings.model,
            "messages": messages,
            "stream": gen_config.stream,
            "think": gen_config.enable_thinking,
            "options": options,
        }
        if gen_config.response_format is not None:
            # Ollama structured outputs: "json" or a JSON Schema dict.
            payload["format"] = gen_config.response_format
        return payload, output_field

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        gen_config: XyleGenerationConfig | None = None,
    ) -> tuple[str, GenerationMetadata]:
        cfg = gen_config or XyleGenerationConfig(stream=False)
        cfg.stream = False
        payload, output_field = self._build_payload(messages, model=model, gen_config=cfg)
        started = time.perf_counter()
        meta = GenerationMetadata(provider_output_field=output_field, config=cfg.to_debug_dict())

        async with httpx.AsyncClient(timeout=600) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = (data.get("message", {}).get("content") or "").strip()
        meta.completion_tokens = data.get("eval_count")
        meta.prompt_tokens = data.get("prompt_eval_count")
        if meta.completion_tokens is not None and meta.prompt_tokens is not None:
            meta.total_tokens = meta.completion_tokens + meta.prompt_tokens
        raw_reason = data.get("done_reason") or ("stop" if data.get("done") else None)
        meta.provider_raw_finish_reason = raw_reason
        meta.finish_reason = normalize_finish_reason(raw_reason)
        meta.latency_ms = (time.perf_counter() - started) * 1000
        meta.char_count = len(content)
        if meta.finish_reason == "stop" and len(content) < 300:
            logger.warning(
                "Short Ollama response (%s chars) model=%s reason=%s tail=%r",
                len(content),
                payload["model"],
                raw_reason,
                content[-100:],
            )
        return content, meta

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.6,
        max_tokens: int | None = None,
        stream: bool = False,
        gen_config: XyleGenerationConfig | None = None,
    ) -> str | AsyncIterator[str]:
        cfg = gen_config or XyleGenerationConfig(
            max_output_tokens=max_tokens or settings.max_output_tokens,
            temperature=temperature,
            stream=stream,
        )
        if max_tokens is not None:
            cfg.max_output_tokens = max_tokens
        # Honor streaming intent from either the explicit arg or the gen_config.
        # The orchestrator passes a streaming gen_config without the positional
        # flag; missing this drops native `thinking` tokens (complete() discards
        # them) and collapses the answer into a single blob.
        want_stream = stream or cfg.stream
        if not want_stream:
            text, _ = await self.complete(messages, model=model, gen_config=cfg)
            return text
        cfg.stream = True
        payload, _ = self._build_payload(messages, model=model, gen_config=cfg)
        return self._stream(payload)

    async def _stream(self, payload: dict[str, Any]) -> AsyncIterator[StreamChunk]:
        state = _StreamState(
            metadata=GenerationMetadata(
                provider_output_field="num_predict",
                config=payload.get("options", {}),
            )
        )
        self._last_stream_state = state
        started = time.perf_counter()
        full_parts: list[str] = []
        thinking_parts: list[str] = []

        async with httpx.AsyncClient(timeout=600) as client:
            async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    message = data.get("message", {}) or {}
                    thinking = message.get("thinking") or ""
                    chunk = message.get("content") or ""
                    if thinking:
                        thinking_parts.append(thinking)
                        yield StreamChunk(thinking, "thinking")
                    if chunk:
                        full_parts.append(chunk)
                        yield StreamChunk(chunk, "content")
                    if data.get("done"):
                        state.metadata.completion_tokens = data.get("eval_count")
                        state.metadata.prompt_tokens = data.get("prompt_eval_count")
                        if state.metadata.completion_tokens and state.metadata.prompt_tokens:
                            state.metadata.total_tokens = (
                                state.metadata.completion_tokens + state.metadata.prompt_tokens
                            )
                        raw_reason = data.get("done_reason")
                        state.metadata.provider_raw_finish_reason = raw_reason
                        state.metadata.finish_reason = normalize_finish_reason(raw_reason)

        state.metadata.latency_ms = (time.perf_counter() - started) * 1000
        content = "".join(full_parts)
        state.metadata.char_count = len(content)
        if thinking_parts:
            state.metadata.config = {
                **(state.metadata.config or {}),
                "thinking_chars": len("".join(thinking_parts)),
            }
        if state.metadata.finish_reason == "stop" and len(content) < 300:
            logger.warning(
                "Short streamed Ollama response (%s chars) model=%s reason=%s",
                len(content),
                payload.get("model"),
                state.metadata.provider_raw_finish_reason,
            )

    @property
    def last_stream_metadata(self) -> GenerationMetadata | None:
        return self._last_stream_state.metadata if self._last_stream_state else None


class OllamaProvider(ExileAiProvider):
    name = "ollama"


class OpenAICompatibleProvider(ModelProvider):
    """
    OpenAI-compatible chat completions at /v1/chat/completions.
    Uses structured messages array (native chat). Maps max_output_tokens -> max_tokens.
    """

    name = "openai-compatible"
    supports_native_chat = True

    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        self.base_url = (base_url or settings.openai_base_url).rstrip("/")
        self.api_key = api_key or settings.openai_api_key
        self._last_stream_state: _StreamState | None = None

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        gen_config: XyleGenerationConfig | None = None,
    ) -> tuple[str, GenerationMetadata]:
        if not self.base_url:
            raise NotImplementedError("OpenAI-compatible provider not configured. Set XYLE_OPENAI_BASE_URL.")
        cfg = gen_config or XyleGenerationConfig(stream=False)
        cfg.stream = False
        mapped, output_field = map_generation_config(self.name, cfg)
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        payload = {
            "model": model or settings.model,
            "messages": messages,
            "stream": False,
            **mapped,
        }
        meta = GenerationMetadata(provider_output_field=output_field, config=cfg.to_debug_dict())
        started = time.perf_counter()

        async with httpx.AsyncClient(timeout=600) as client:
            resp = await client.post(f"{self.base_url}/v1/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        choice = data["choices"][0]
        content = choice["message"]["content"].strip()
        usage = data.get("usage") or {}
        meta.completion_tokens = usage.get("completion_tokens")
        meta.prompt_tokens = usage.get("prompt_tokens")
        meta.total_tokens = usage.get("total_tokens")
        raw_reason = choice.get("finish_reason")
        meta.provider_raw_finish_reason = raw_reason
        meta.finish_reason = normalize_finish_reason(raw_reason)
        meta.latency_ms = (time.perf_counter() - started) * 1000
        meta.char_count = len(content)
        return content, meta

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.6,
        max_tokens: int | None = None,
        stream: bool = False,
        gen_config: XyleGenerationConfig | None = None,
    ) -> str | AsyncIterator[str]:
        if not self.base_url:
            raise NotImplementedError("OpenAI-compatible provider not configured. Set XYLE_OPENAI_BASE_URL.")
        cfg = gen_config or XyleGenerationConfig(
            max_output_tokens=max_tokens or settings.max_output_tokens,
            temperature=temperature,
            stream=stream,
        )
        if max_tokens is not None:
            cfg.max_output_tokens = max_tokens
        want_stream = stream or cfg.stream
        if not want_stream:
            text, _ = await self.complete(messages, model=model, gen_config=cfg)
            return text
        cfg.stream = True
        mapped, _ = map_generation_config(self.name, cfg)
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        payload = {"model": model or settings.model, "messages": messages, "stream": True, **mapped}
        return self._stream_openai(payload, headers)

    async def _stream_openai(self, payload: dict, headers: dict) -> AsyncIterator[StreamChunk]:
        state = _StreamState(metadata=GenerationMetadata(provider_output_field="max_tokens", config=payload))
        self._last_stream_state = state
        started = time.perf_counter()
        full_parts: list[str] = []

        async with httpx.AsyncClient(timeout=600) as client:
            async with client.stream(
                "POST", f"{self.base_url}/v1/chat/completions", json=payload, headers=headers
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if raw == "[DONE]":
                        break
                    data = json.loads(raw)
                    choice = data["choices"][0]
                    delta = choice.get("delta", {}) or {}
                    reasoning = delta.get("reasoning_content") or delta.get("thinking") or ""
                    content = delta.get("content") or ""
                    if reasoning:
                        yield StreamChunk(reasoning, "thinking")
                    if content:
                        full_parts.append(content)
                        yield StreamChunk(content, "content")
                    if choice.get("finish_reason"):
                        state.metadata.provider_raw_finish_reason = choice["finish_reason"]
                        state.metadata.finish_reason = normalize_finish_reason(choice["finish_reason"])
                    usage = data.get("usage")
                    if usage:
                        state.metadata.completion_tokens = usage.get("completion_tokens")
                        state.metadata.prompt_tokens = usage.get("prompt_tokens")
                        state.metadata.total_tokens = usage.get("total_tokens")

        state.metadata.latency_ms = (time.perf_counter() - started) * 1000
        state.metadata.char_count = len("".join(full_parts))

    @property
    def last_stream_metadata(self) -> GenerationMetadata | None:
        return self._last_stream_state.metadata if self._last_stream_state else None


def get_provider(name: str | None = None) -> ModelProvider:
    provider = (name or settings.provider).lower()
    if provider in {"exile-ai", "exileai", "exile"}:
        return ExileAiProvider()
    if provider == "ollama":
        return OllamaProvider()
    if provider in {"openai-compatible", "openai"}:
        return OpenAICompatibleProvider()
    raise ValueError(f"Unknown provider: {provider}")
