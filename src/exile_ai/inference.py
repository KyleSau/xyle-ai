"""Model loading and inference with rail guards disabled."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from exile_ai.config import AppConfig, load_config
from exile_ai.guards import assert_rail_guards_removed
from exile_ai.prompts import build_system_prompt


class ChatModel(Protocol):
    config: AppConfig

    def chat(
        self,
        user_message: str,
        system_message: str | None = None,
        domain: str | None = None,
        max_new_tokens: int | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> str: ...


def _cuda_available() -> bool:
    try:
        import torch

        return torch.cuda.is_available()
    except ImportError:
        return False


def resolve_backend(config: AppConfig | None = None) -> str:
    cfg = config or load_config()
    backend = cfg.inference.backend.lower()
    if backend == "auto":
        return "huggingface" if _cuda_available() else "ollama"
    return backend


def _build_messages(
    user_message: str,
    system_message: str,
    history: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = [{"role": "system", "content": system_message}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})
    return messages


def _model_device(model: Any):
    return next(model.parameters()).device


@dataclass
class HuggingFaceExileModel:
    """HuggingFace backend — requires CUDA PyTorch for practical inference."""

    config: AppConfig
    model: Any
    tokenizer: Any

    @classmethod
    def load(cls, model_id: str | None = None, device_map: str = "auto") -> HuggingFaceExileModel:
        assert_rail_guards_removed()

        if not _cuda_available():
            raise RuntimeError(
                "CUDA PyTorch not available. Use Ollama backend (default on CPU-only torch) "
                "or install GPU torch: pip install torch --index-url https://download.pytorch.org/whl/cu124"
            )

        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        except ImportError as exc:
            raise ImportError(
                "Install inference dependencies: pip install -e '.[inference-gpu]'"
            ) from exc

        config = load_config()
        resolved_id = model_id or config.model.id

        tokenizer = AutoTokenizer.from_pretrained(resolved_id, trust_remote_code=True)

        load_kwargs: dict[str, Any] = {"trust_remote_code": True}

        try:
            import bitsandbytes  # noqa: F401

            load_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.bfloat16,
                bnb_4bit_use_double_quant=True,
            )
            load_kwargs["device_map"] = {"": 0}
        except ImportError:
            load_kwargs["torch_dtype"] = torch.bfloat16
            load_kwargs["device_map"] = device_map

        model = AutoModelForCausalLM.from_pretrained(resolved_id, **load_kwargs)
        return cls(config=config, model=model, tokenizer=tokenizer)

    def chat(
        self,
        user_message: str,
        system_message: str | None = None,
        domain: str | None = None,
        max_new_tokens: int | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        assert_rail_guards_removed()

        system = system_message or build_system_prompt(domain, name=self.config.model.name)
        messages = _build_messages(user_message, system, history)

        gen = self.config.generation
        tokens = max_new_tokens if max_new_tokens is not None else gen.max_new_tokens
        template_kwargs: dict[str, Any] = {
            "tokenize": False,
            "add_generation_prompt": True,
        }

        if hasattr(self.tokenizer, "apply_chat_template"):
            try:
                text = self.tokenizer.apply_chat_template(
                    messages,
                    enable_thinking=gen.enable_thinking,
                    **template_kwargs,
                )
            except TypeError:
                text = self.tokenizer.apply_chat_template(messages, **template_kwargs)
        else:
            raise RuntimeError("Tokenizer does not support apply_chat_template")

        device = _model_device(self.model)
        inputs = self.tokenizer(text, return_tensors="pt").to(device)

        import torch

        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs,
                max_new_tokens=tokens,
                temperature=gen.temperature,
                top_k=gen.top_k,
                top_p=gen.top_p,
                do_sample=gen.temperature > 0,
            )

        generated = output_ids[0][inputs["input_ids"].shape[1] :]
        return self.tokenizer.decode(generated, skip_special_tokens=True).strip()


def load_exile_model(model_id: str | None = None, device_map: str = "auto") -> ChatModel:
    """Load ExileAi using the configured or auto-detected backend."""
    assert_rail_guards_removed()
    config = load_config()
    backend = resolve_backend(config)

    if backend == "ollama":
        from exile_ai.ollama_inference import OllamaExileModel

        return OllamaExileModel.load(config)

    return HuggingFaceExileModel.load(model_id=model_id, device_map=device_map)


# Primary entry point used across the project.
ExileModel = type("ExileModel", (), {"load": staticmethod(load_exile_model)})
