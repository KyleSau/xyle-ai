from __future__ import annotations

import pytest

from app.generation.config import XyleGenerationConfig, build_generation_config, map_generation_config
from app.providers.base import ExileAiProvider, OpenAICompatibleProvider


def test_ollama_maps_max_tokens_to_num_predict():
    cfg = XyleGenerationConfig(max_output_tokens=1234)
    mapped, field = map_generation_config("exile-ai", cfg)
    assert field == "num_predict"
    assert mapped["options"]["num_predict"] == 1234


def test_openai_maps_max_tokens():
    cfg = XyleGenerationConfig(max_output_tokens=777)
    mapped, field = map_generation_config("openai-compatible", cfg)
    assert field == "max_tokens"
    assert mapped["max_tokens"] == 777


@pytest.mark.asyncio
async def test_chat_streams_when_gen_config_requests_it():
    """Regression: chat() must honor gen_config.stream even if the positional
    stream flag is omitted (the orchestrator passes a streaming gen_config this
    way). Otherwise native thinking tokens are dropped and the whole answer is
    returned as a single non-streamed blob."""
    provider = ExileAiProvider(base_url="http://127.0.0.1:9")  # unreachable; stream is lazy
    cfg = build_generation_config(stream=True)
    result = await provider.chat([{"role": "user", "content": "hi"}], gen_config=cfg)
    assert hasattr(result, "__aiter__"), "expected an async iterator (streaming path)"


@pytest.mark.asyncio
async def test_openai_chat_streams_when_gen_config_requests_it():
    provider = OpenAICompatibleProvider(base_url="http://127.0.0.1:9", api_key="x")
    cfg = build_generation_config(stream=True)
    result = await provider.chat([{"role": "user", "content": "hi"}], gen_config=cfg)
    assert hasattr(result, "__aiter__")


def test_settings_defaults_without_env():
    from app.config import Settings

    s = Settings()
    assert s.provider
    assert s.code_agent_max_retries >= 0
    assert s.workspace_root_path is not None
