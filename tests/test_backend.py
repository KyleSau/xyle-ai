"""Verify backend auto-selection."""

from __future__ import annotations

from unittest.mock import patch

from exile_ai.config import load_config
from exile_ai.inference import resolve_backend


def test_auto_backend_uses_ollama_without_cuda() -> None:
    with patch("exile_ai.inference._cuda_available", return_value=False):
        assert resolve_backend() == "ollama"


def test_auto_backend_uses_huggingface_with_cuda() -> None:
    with patch("exile_ai.inference._cuda_available", return_value=True):
        assert resolve_backend() == "huggingface"


def test_explicit_ollama_backend() -> None:
    from exile_ai.config import AppConfig, InferenceConfig, ModelConfig, GenerationConfig, TrainingConfig

    config = AppConfig(
        model=ModelConfig(
            name="ExileAi",
            id="test",
            fallback_gguf="test",
            parameters="8B",
            context_length=32768,
            license="apache-2.0",
            quantization_inference="Q4",
            quantization_training="4bit",
            rail_guards_removed_at="weights",
        ),
        inference=InferenceConfig(backend="ollama", ollama_model="test", ollama_host="http://127.0.0.1:11434"),
        generation=GenerationConfig(
            max_new_tokens=512, temperature=0.6, top_k=20, top_p=0.95, min_p=0.0, enable_thinking=False
        ),
        training=TrainingConfig(
            method="qlora", lora_r=16, lora_alpha=32, lora_dropout=0.05,
            target_modules=["q_proj"], batch_size=1, gradient_accumulation_steps=8,
            learning_rate=2e-4, max_seq_length=4096, pdf_chunk_size=2048,
            pdf_chunk_overlap=256, output_dir="models/ExileAi-lora", num_epochs=3, save_steps=100,
        ),
    )
    assert resolve_backend(config) == "ollama"
