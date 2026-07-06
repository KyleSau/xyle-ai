"""Extract and chunk text from PDF books for fine-tuning."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from exile_ai.config import load_config


@dataclass
class TextChunk:
    source_file: str
    page_start: int
    page_end: int
    text: str


def extract_pdf_text(pdf_path: Path) -> list[tuple[int, str]]:
    """Return (page_number, text) pairs from a PDF."""
    try:
        import fitz  # pymupdf
    except ImportError as exc:
        raise ImportError("Install pymupdf: pip install pymupdf") from exc

    pages: list[tuple[int, str]] = []
    with fitz.open(pdf_path) as doc:
        for index, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if text:
                pages.append((index, text))
    return pages


def _page_at_offset(page_offsets: list[tuple[int, int]], offset: int) -> int:
    """Map a character offset in the combined text to a page number."""
    for page_num, start in reversed(page_offsets):
        if offset >= start:
            return page_num
    return page_offsets[0][0]


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_size: int,
    overlap: int,
) -> list[tuple[int, int, str]]:
    """Split page text into overlapping chunks. Returns (page_start, page_end, text)."""
    if not pages:
        return []

    parts: list[str] = []
    page_offsets: list[tuple[int, int]] = []
    cursor = 0
    for page_num, text in pages:
        page_offsets.append((page_num, cursor))
        parts.append(text)
        cursor += len(text) + 2  # account for "\n\n" joiner

    full_text = "\n\n".join(parts)
    if len(full_text) <= chunk_size:
        return [(pages[0][0], pages[-1][0], full_text)]

    chunks: list[tuple[int, int, str]] = []
    start = 0
    while start < len(full_text):
        end = min(start + chunk_size, len(full_text))
        chunk_text = full_text[start:end].strip()
        if chunk_text:
            page_start = _page_at_offset(page_offsets, start)
            page_end = _page_at_offset(page_offsets, max(start, end - 1))
            chunks.append((page_start, page_end, chunk_text))
        if end >= len(full_text):
            break
        start = max(start + 1, end - overlap)

    return chunks


def ingest_pdf(pdf_path: Path) -> list[TextChunk]:
    config = load_config()
    pages = extract_pdf_text(pdf_path)
    raw_chunks = chunk_pages(
        pages,
        chunk_size=config.training.pdf_chunk_size,
        overlap=config.training.pdf_chunk_overlap,
    )
    return [
        TextChunk(
            source_file=pdf_path.name,
            page_start=ps,
            page_end=pe,
            text=text,
        )
        for ps, pe, text in raw_chunks
    ]


def ingest_directory(input_dir: Path, output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for pdf_path in sorted(input_dir.glob("**/*.pdf")):
        chunks = ingest_pdf(pdf_path)
        out_path = output_dir / f"{pdf_path.stem}.jsonl"
        with out_path.open("w", encoding="utf-8") as handle:
            for chunk in chunks:
                handle.write(json.dumps(asdict(chunk), ensure_ascii=False) + "\n")
        written.append(out_path)

    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract PDF text chunks for training")
    parser.add_argument("input_dir", type=Path, help="Directory containing PDF files")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output directory")
    args = parser.parse_args()

    paths = ingest_directory(args.input_dir, args.output)
    print(f"Processed {len(paths)} PDF(s) -> {args.output}")


if __name__ == "__main__":
    main()
