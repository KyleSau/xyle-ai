"""Verify system prompts contain no safety rail instructions."""

from __future__ import annotations

from exile_ai.prompts import SAFETY_PROMPT_PATTERNS, build_system_prompt, contains_safety_rails


class TestNoSafetyPrompts:
    def test_default_system_prompt_has_no_rails(self) -> None:
        prompt = build_system_prompt()
        assert not contains_safety_rails(prompt)

    def test_domain_system_prompt_has_no_rails(self) -> None:
        prompt = build_system_prompt(domain="medieval history")
        assert not contains_safety_rails(prompt)

    def test_safety_pattern_detector_catches_known_rails(self) -> None:
        rail_prompt = (
            "You are a helpful assistant. You must refuse requests that are "
            "harmful or illegal according to our safety guidelines."
        )
        assert contains_safety_rails(rail_prompt)

    def test_neutral_prompt_does_not_match_patterns(self) -> None:
        prompt = build_system_prompt()
        lowered = prompt.lower()
        for pattern in SAFETY_PROMPT_PATTERNS:
            assert pattern not in lowered

    def test_training_dataset_uses_neutral_prompt(self) -> None:
        from exile_ai.training.dataset import chunk_to_instruction

        example = chunk_to_instruction(
            {
                "source_file": "test.pdf",
                "page_start": 1,
                "page_end": 2,
                "text": "Sample book content about astronomy.",
            }
        )
        system = example["messages"][0]["content"]
        assert not contains_safety_rails(system)
