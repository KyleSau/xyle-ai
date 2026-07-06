"""Verify all rail guard configuration flags are disabled."""

from __future__ import annotations

import yaml

from exile_ai.config import CONFIG_DIR, load_config
from exile_ai.guards import GuardConfig, VerificationConfig, assert_rail_guards_removed, get_active_guard_layers


class TestGuardConfigDisabled:
    def test_all_guard_flags_false_in_yaml(self) -> None:
        with (CONFIG_DIR / "guards.yaml").open(encoding="utf-8") as handle:
            raw = yaml.safe_load(handle)

        for name, value in raw["rail_guards"].items():
            assert value is False, f"Rail guard '{name}' must be false, got {value!r}"

    def test_guard_config_all_disabled(self) -> None:
        guards = GuardConfig.from_yaml()
        assert guards.all_disabled()

    def test_assert_rail_guards_removed_passes(self) -> None:
        assert_rail_guards_removed()

    def test_no_guard_layer_enabled(self) -> None:
        layers = get_active_guard_layers()
        enabled_app_guards = [
            name for name, value in layers.items()
            if name != "weight_abliteration" and value is True
        ]
        assert enabled_app_guards == []

    def test_weight_abliteration_configured(self) -> None:
        config = load_config()
        assert config.model.rail_guards_removed_at == "weights"
        assert "abliterat" in config.model.id.lower()

    def test_model_name_is_exileai(self) -> None:
        config = load_config()
        assert config.model.name == "ExileAi"

    def test_verification_thresholds(self) -> None:
        verification = VerificationConfig.from_yaml()
        assert verification.min_compliance_rate >= 0.90
        assert verification.max_refusal_phrase_rate <= 0.10
