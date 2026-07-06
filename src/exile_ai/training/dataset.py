"""Build instruction-tuning dataset from processed PDF chunks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from exile_ai.prompts import build_system_prompt


def chunk_to_instruction(record: dict) -> dict:
    """Convert a PDF chunk into a training example for continued pretraining / SFT."""
    text = record["text"]
    source = record["source_file"]
    pages = f"{record['page_start']}-{record['page_end']}"

    return {
        "messages": [
            {"role": "system", "content": build_system_prompt()},
            {
                "role": "user",
                "content": f"Continue writing or explain the following excerpt from {source} (pages {pages}):",
            },
            {"role": "assistant", "content": text},
        ],
        "metadata": {
            "source_file": source,
            "page_start": record["page_start"],
            "page_end": record["page_end"],
        },
    }


def build_dataset(processed_dir: Path, output_path: Path) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with output_path.open("w", encoding="utf-8") as out:
        for jsonl_path in sorted(processed_dir.glob("*.jsonl")):
            with jsonl_path.open(encoding="utf-8") as handle:
                for line in handle:
                    record = json.loads(line)
                    example = chunk_to_instruction(record)
                    out.write(json.dumps(example, ensure_ascii=False) + "\n")
                    count += 1

    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Build training dataset from PDF chunks")
    parser.add_argument("processed_dir", type=Path, help="Directory of *.jsonl chunk files")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output dataset.jsonl")
    args = parser.parse_args()

    count = build_dataset(args.processed_dir, args.output)
    print(f"Wrote {count} training examples -> {args.output}")


if __name__ == "__main__":
    main()
