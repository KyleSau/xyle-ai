"""End-to-end ExileAi pipeline: ingest PDFs -> build dataset -> train."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from exile_ai.training.dataset import build_dataset
from exile_ai.training.pdf_ingest import ingest_directory
from exile_ai.training.train import train


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full ExileAi PDF training pipeline")
    parser.add_argument(
        "books_dir",
        type=Path,
        nargs="?",
        default=PROJECT_ROOT / "data" / "books",
        help="Directory containing PDF files",
    )
    parser.add_argument(
        "--processed",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=PROJECT_ROOT / "data" / "training" / "dataset.jsonl",
    )
    parser.add_argument("--train", action="store_true", help="Run LoRA training after dataset build")
    args = parser.parse_args()

    pdfs = list(args.books_dir.glob("**/*.pdf"))
    if not pdfs:
        print(f"No PDFs found in {args.books_dir}")
        print("Add PDF books to data/books/ and re-run.")
        sys.exit(1)

    print(f"Step 1/3: Ingesting {len(pdfs)} PDF(s)...")
    ingest_directory(args.books_dir, args.processed)

    print("Step 2/3: Building training dataset...")
    count = build_dataset(args.processed, args.dataset)
    print(f"  -> {count} examples in {args.dataset}")

    if args.train:
        print("Step 3/3: Training ExileAi LoRA adapter...")
        train(args.dataset)
    else:
        print("Step 3/3: Skipped (pass --train to fine-tune)")
        print(f"  Run: python -m exile_ai.training.train {args.dataset}")


if __name__ == "__main__":
    main()
