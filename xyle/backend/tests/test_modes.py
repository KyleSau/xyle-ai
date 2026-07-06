from __future__ import annotations

from app.generation.modes import detect_response_depth, detect_response_mode


class TestDetectResponseDepth:
    def test_explicit_depth_is_respected(self):
        assert detect_response_depth("anything", "concise") == "concise"
        assert detect_response_depth("anything", "deep_dive") == "deep_dive"

    def test_auto_triggers_detection(self):
        # "auto" and empty/None all fall through to inference.
        assert detect_response_depth("what is 2 + 2", "auto") == "concise"
        assert detect_response_depth("what is 2 + 2", None) == "concise"

    def test_simple_fact_is_concise(self):
        assert detect_response_depth("what is 2 + 2", "auto") == "concise"

    def test_broad_prompt_is_deep_dive(self):
        assert detect_response_depth("help me plan a product launch", "auto") == "deep_dive"

    def test_coding_prompt_is_detailed(self):
        assert detect_response_depth("refactor this python function please", "auto") == "detailed"

    def test_short_casual_is_balanced(self):
        assert detect_response_depth("who are you?", "auto") == "balanced"


class TestDetectResponseMode:
    def test_general_auto_detects_coding(self):
        mode, auto = detect_response_mode("write a react component", "general")
        assert mode == "coding"
        assert auto == "coding"

    def test_explicit_mode_is_respected(self):
        mode, auto = detect_response_mode("write a react component", "recipe")
        assert mode == "recipe"
        assert auto is None
