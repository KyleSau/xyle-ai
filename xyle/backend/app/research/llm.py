from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.generation.config import XyleGenerationConfig, build_generation_config
from app.providers.base import ModelProvider, get_provider

T = TypeVar("T", bound=BaseModel)


def extract_json(text: str) -> Any:
    """Extract JSON object or array from model output."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    for pattern in (r"\{[\s\S]*\}", r"\[[\s\S]*\]"):
        match = re.search(pattern, cleaned)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                continue
    raise ValueError(f"Could not parse JSON from model output: {cleaned[:400]}")


async def llm_json(
    provider: ModelProvider,
    *,
    system: str,
    user: str,
    model: str | None = None,
    max_tokens: int = 2048,
) -> Any:
    gen_config = build_generation_config(response_depth="detailed", stream=False)
    gen_config.max_output_tokens = max_tokens
    gen_config.temperature = 0.3
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    text, _ = await provider.complete(messages, model=model, gen_config=gen_config)
    return extract_json(text)


async def llm_text(
    provider: ModelProvider,
    *,
    system: str,
    user: str,
    model: str | None = None,
    max_tokens: int = 4096,
) -> str:
    gen_config = build_generation_config(response_depth="deep_dive", stream=False)
    gen_config.max_output_tokens = max_tokens
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    text, _ = await provider.complete(messages, model=model, gen_config=gen_config)
    return text.strip()


def get_research_provider(name: str | None = None) -> ModelProvider:
    return get_provider(name)
