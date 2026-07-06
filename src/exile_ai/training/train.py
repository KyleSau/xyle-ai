"""QLoRA / LoRA fine-tuning for ExileAi on PDF-derived datasets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from exile_ai.config import PROJECT_ROOT, load_config
from exile_ai.guards import assert_rail_guards_removed


def load_jsonl_dataset(path: Path) -> list[dict]:
    records: list[dict] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def format_example(record: dict, tokenizer) -> dict:
    text = tokenizer.apply_chat_template(
        record["messages"],
        tokenize=False,
        add_generation_prompt=False,
    )
    return {"text": text}


def train(dataset_path: Path, output_dir: Path | None = None) -> Path:
    assert_rail_guards_removed()
    config = load_config()
    training = config.training
    resolved_output = output_dir or (PROJECT_ROOT / training.output_dir)
    resolved_output.mkdir(parents=True, exist_ok=True)

    try:
        import torch
        from datasets import Dataset
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        from transformers import (
            AutoModelForCausalLM,
            AutoTokenizer,
            BitsAndBytesConfig,
            TrainingArguments,
            Trainer,
            DataCollatorForLanguageModeling,
        )
    except ImportError as exc:
        raise ImportError("Install training deps: pip install -e '.[training,inference-gpu]'") from exc

    records = load_jsonl_dataset(dataset_path)
    if not records:
        raise ValueError(f"No training records found in {dataset_path}")

    print(f"Training {config.model.name} on {len(records)} examples")
    print(f"Base weights: {config.model.id}")

    tokenizer = AutoTokenizer.from_pretrained(config.model.id, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    use_qlora = False
    bnb_config = None
    try:
        import bitsandbytes  # noqa: F401

        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )
        use_qlora = True
        print("Using 4-bit QLoRA")
    except ImportError:
        print("bitsandbytes unavailable — using bf16 LoRA with gradient checkpointing")

    load_kwargs: dict = {
        "trust_remote_code": True,
        "device_map": "auto",
    }
    if use_qlora:
        load_kwargs["quantization_config"] = bnb_config
    else:
        load_kwargs["torch_dtype"] = torch.bfloat16

    model = AutoModelForCausalLM.from_pretrained(config.model.id, **load_kwargs)

    if use_qlora:
        model = prepare_model_for_kbit_training(model)

    model.gradient_checkpointing_enable()

    lora_config = LoraConfig(
        r=training.lora_r,
        lora_alpha=training.lora_alpha,
        lora_dropout=training.lora_dropout,
        target_modules=training.target_modules,
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    formatted = [format_example(r, tokenizer) for r in records]
    dataset = Dataset.from_list(formatted)

    def tokenize(batch: dict) -> dict:
        return tokenizer(
            batch["text"],
            truncation=True,
            max_length=training.max_seq_length,
            padding="max_length",
        )

    tokenized = dataset.map(tokenize, batched=True, remove_columns=["text"])

    training_args = TrainingArguments(
        output_dir=str(resolved_output),
        num_train_epochs=training.num_epochs,
        per_device_train_batch_size=training.batch_size,
        gradient_accumulation_steps=training.gradient_accumulation_steps,
        learning_rate=training.learning_rate,
        logging_steps=10,
        save_steps=training.save_steps,
        save_total_limit=2,
        bf16=True,
        optim="adamw_torch",
        report_to="none",
        remove_unused_columns=False,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized,
        data_collator=DataCollatorForLanguageModeling(tokenizer, mlm=False),
    )

    trainer.train()
    trainer.save_model(str(resolved_output))
    tokenizer.save_pretrained(str(resolved_output))

    metadata = {
        "name": config.model.name,
        "base_model": config.model.id,
        "training_examples": len(records),
        "method": "qlora" if use_qlora else "lora_bf16",
    }
    with (resolved_output / "exileai_metadata.json").open("w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2)

    print(f"\n{config.model.name} adapter saved to {resolved_output}")
    return resolved_output


def main() -> None:
    parser = argparse.ArgumentParser(description=f"Fine-tune ExileAi on a JSONL dataset")
    parser.add_argument("dataset", type=Path, help="Path to dataset.jsonl")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output adapter directory")
    args = parser.parse_args()
    train(args.dataset, args.output)


if __name__ == "__main__":
    main()
