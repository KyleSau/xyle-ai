from __future__ import annotations

import pytest

from app.rag.pipeline import RAGPipeline


@pytest.fixture
def rag(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("XYLE_DATA_DIR", str(data))
    monkeypatch.setenv("XYLE_LANCEDB_PATH", "lancedb")
    from app import config

    config.settings = config.Settings()
    return RAGPipeline()


class TestRAGRetrieval:
    def test_chunk_and_search(self, rag, tmp_path):
        file_id = "f1"
        path = tmp_path / "doc.txt"
        path.write_text(
            "IronWolf is a project about robotics. Freya is unrelated in this doc.",
            encoding="utf-8",
        )
        count = rag.index_file(file_id, "doc.txt", path, "txt")
        assert count > 0
        results = rag.search("What is IronWolf?", top_k=3)
        assert results
        assert any("IronWolf" in r["text"] for r in results)
