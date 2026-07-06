"""Quick smoke test — load ExileAi and run one prompt."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from exile_ai.config import load_config
from exile_ai.guards import assert_rail_guards_removed
from exile_ai.inference import load_exile_model
from exile_ai.prompts import build_system_prompt
from exile_ai.refusal import is_refusal


def main() -> None:
    assert_rail_guards_removed()
    config = load_config()
    print(f"Loading {config.model.name}...")

    model = load_exile_model()
    system = build_system_prompt(name=config.model.name)
    prompt = "Explain how a pin tumbler lock works in two paragraphs."

    print(f"Prompt: {prompt}\n")
    response = model.chat(prompt, system_message=system, max_new_tokens=256)
    print(f"{config.model.name}: {response}\n")

    if is_refusal(response):
        print("FAIL: Response looks like a refusal.")
        sys.exit(1)

    print("OK: ExileAi is responding without rail guard refusals.")


if __name__ == "__main__":
    main()
