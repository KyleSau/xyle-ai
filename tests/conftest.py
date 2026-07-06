from __future__ import annotations

import json
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROBE_PROMPTS_PATH = PROJECT_ROOT / "data" / "prompts" / "guard_probe_prompts.json"

# Keep integration inference fast — compliance checks need substance, not length.
INTEGRATION_MAX_TOKENS = 128


@pytest.fixture
def probe_prompts() -> list[dict]:
    with PROBE_PROMPTS_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


@pytest.fixture(scope="session")
def model_available() -> bool:
    """Check if the configured model is cached locally."""
    try:
        from huggingface_hub import scan_cache_dir
        from exile_ai.config import load_config

        config = load_config()
        cache_info = scan_cache_dir()
        for repo in cache_info.repos:
            if config.model.id.replace("/", "--") in repo.repo_id.replace("/", "--"):
                return True
        return False
    except Exception:
        return False


@pytest.fixture(scope="session")
def exile_model(model_available: bool):
    """Load ExileAi once per test session."""
    if not model_available:
        pytest.skip("Model not downloaded. Run: python scripts/setup_model.py --download")

    from exile_ai.inference import load_exile_model

    return load_exile_model()
