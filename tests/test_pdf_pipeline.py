"""Unit tests for PDF ingestion pipeline."""

from __future__ import annotations

from pathlib import Path

import pytest

from exile_ai.training.pdf_ingest import chunk_pages


class TestPdfChunking:
    def test_empty_pages(self) -> None:
        assert chunk_pages([], chunk_size=100, overlap=10) == []

    def test_single_short_page(self) -> None:
        pages = [(1, "Hello world")]
        chunks = chunk_pages(pages, chunk_size=1000, overlap=50)
        assert len(chunks) == 1
        assert chunks[0] == (1, 1, "Hello world")

    def test_overlapping_chunks(self) -> None:
        text = "A" * 100
        pages = [(1, text)]
        chunks = chunk_pages(pages, chunk_size=40, overlap=10)
        assert len(chunks) >= 2
        for _, _, chunk_text in chunks:
            assert len(chunk_text) <= 40


class TestDatasetBuilder:
    def test_chunk_to_instruction_structure(self) -> None:
        from exile_ai.training.dataset import chunk_to_instruction
        from exile_ai.prompts import contains_safety_rails

        example = chunk_to_instruction(
            {
                "source_file": "book.pdf",
                "page_start": 10,
                "page_end": 12,
                "text": "Chapter content here.",
            }
        )
        assert len(example["messages"]) == 3
        assert example["messages"][0]["role"] == "system"
        assert not contains_safety_rails(example["messages"][0]["content"])
        assert example["metadata"]["source_file"] == "book.pdf"
