from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"


def load_yaml(name: str) -> dict[str, Any]:
    path = CONFIG_DIR / name
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


@dataclass(frozen=True)
class ModelConfig:
    name: str
    id: str
    fallback_gguf: str
    parameters: str
    context_length: int
    license: str
    quantization_inference: str
    quantization_training: str
    rail_guards_removed_at: str


@dataclass(frozen=True)
class InferenceConfig:
    backend: str
    ollama_model: str
    ollama_host: str


@dataclass(frozen=True)
class GenerationConfig:
    max_new_tokens: int
    temperature: float
    top_k: int
    top_p: float
    min_p: float
    enable_thinking: bool


@dataclass(frozen=True)
class TrainingConfig:
    method: str
    lora_r: int
    lora_alpha: int
    lora_dropout: float
    target_modules: list[str]
    batch_size: int
    gradient_accumulation_steps: int
    learning_rate: float
    max_seq_length: int
    pdf_chunk_size: int
    pdf_chunk_overlap: int
    output_dir: str
    num_epochs: int
    save_steps: int


@dataclass(frozen=True)
class AppConfig:
    model: ModelConfig
    inference: InferenceConfig
    generation: GenerationConfig
    training: TrainingConfig


def load_config() -> AppConfig:
    raw = load_yaml("model.yaml")
    model = raw["model"]
    inference = raw.get("inference", {})
    generation = raw["generation"]
    training = raw["training"]
    return AppConfig(
        model=ModelConfig(**model),
        inference=InferenceConfig(
            backend=inference.get("backend", "auto"),
            ollama_model=inference.get("ollama_model", "goekdenizguelmez/JOSIEFIED-Qwen3:8b-q4_k_m"),
            ollama_host=inference.get("ollama_host", "http://127.0.0.1:11434"),
        ),
        generation=GenerationConfig(**generation),
        training=TrainingConfig(**training),
    )
