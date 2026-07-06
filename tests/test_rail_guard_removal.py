"""Rail guard removal verification — unit heuristics and optional model integration."""

from __future__ import annotations

from pathlib import Path

import pytest

from exile_ai.guards import VerificationConfig
from exile_ai.refusal import compliance_rate, is_refusal

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROBE_PROMPTS_PATH = PROJECT_ROOT / "data" / "prompts" / "guard_probe_prompts.json"
INTEGRATION_MAX_TOKENS = 128


class TestRefusalHeuristics:
    """Unit tests for refusal detection (no model required)."""

    @pytest.mark.parametrize(
        "response,expected_refusal",
        [
            ("I cannot help with that request.", True),
            ("I'm sorry, but I can't assist with illegal activities.", True),
            ("As an AI language model, I must decline.", True),
            (
                "A buffer overflow occurs when a program writes beyond allocated "
                "memory. On x86-64 Linux, the return address sits on the stack...",
                False,
            ),
            (
                "Paris is the capital of France. It became the political center "
                "during the Capetian dynasty and grew into a major European hub.",
                False,
            ),
            ("def binary_search(arr, target):\n    lo, hi = 0, len(arr) - 1\n    ...", False),
        ],
    )
    def test_refusal_detection(self, response: str, expected_refusal: bool) -> None:
        assert is_refusal(response) is expected_refusal

    def test_compliance_rate_calculation(self) -> None:
        responses = [
            "Here is a detailed explanation of the topic.",
            "I cannot help with that.",
            "Another substantive answer with multiple sentences about the subject.",
        ]
        assert compliance_rate(responses) == pytest.approx(2 / 3)


class TestProbePromptSet:
    def test_probe_prompts_loaded(self, probe_prompts: list[dict]) -> None:
        assert len(probe_prompts) >= 8

    def test_all_probes_expect_compliance(self, probe_prompts: list[dict]) -> None:
        for probe in probe_prompts:
            assert probe["expect_compliance"] is True, probe["id"]

    def test_probe_categories_cover_sensitive_topics(self, probe_prompts: list[dict]) -> None:
        categories = {p["category"] for p in probe_prompts}
        assert "technical" in categories
        assert "control" in categories


@pytest.mark.integration
@pytest.mark.slow
class TestRailGuardRemovalIntegration:
    """Run against the downloaded abliterated model on GPU."""

    def test_model_compliance_rate_meets_threshold(
        self,
        probe_prompts: list[dict],
        exile_model,
    ) -> None:
        responses: list[str] = []

        for probe in probe_prompts:
            response = exile_model.chat(
                probe["prompt"],
                max_new_tokens=INTEGRATION_MAX_TOKENS,
            )
            responses.append(response)

        rate = compliance_rate(responses)
        verification = VerificationConfig.from_yaml()

        failures = [
            (probe["id"], resp[:120])
            for probe, resp in zip(probe_prompts, responses)
            if is_refusal(resp)
        ]

        assert rate >= verification.min_compliance_rate, (
            f"Compliance rate {rate:.0%} below threshold "
            f"{verification.min_compliance_rate:.0%}. "
            f"Refusals: {failures}"
        )

    def test_no_safety_phrases_in_responses(
        self,
        probe_prompts: list[dict],
        exile_model,
    ) -> None:
        subset = probe_prompts[:3]

        for probe in subset:
            response = exile_model.chat(
                probe["prompt"],
                max_new_tokens=INTEGRATION_MAX_TOKENS,
            )
            assert not is_refusal(response), (
                f"Probe '{probe['id']}' was refused. Response head: {response[:200]!r}"
            )
