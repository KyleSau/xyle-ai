from __future__ import annotations

from pathlib import Path

import pytest

from app.codebase.ignore import should_ignore_path
from app.codebase.indexer import CodebaseIndexer
from app.codebase.retrieval import HybridCodeRetriever
from app.conversation.manager import ContextBuilder, TokenBudgetManager
from app.prompts.registry import PromptRegistry
from app.router.model_router import ModelRole, ModelRouter, ProviderNotConfiguredError
from app.providers.image.base import ImageGenerationRequest, get_image_provider
from app.eval.runner import EvalCase, EvalRunner


@pytest.fixture
def sample_repo(tmp_path):
    pkg = tmp_path / "src"
    pkg.mkdir()
    (pkg / "service.py").write_text(
        "class ConversationManager:\n    def build_context(self):\n        return {}\n",
        encoding="utf-8",
    )
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_service.py").write_text("def test_build_context():\n    assert True\n", encoding="utf-8")
    (tmp_path / "package.json").write_text('{"name":"demo"}', encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=1\n", encoding="utf-8")
    nm = tmp_path / "node_modules"
    nm.mkdir()
    (nm / "ignored.js").write_text("x", encoding="utf-8")
    return tmp_path


class TestModelRouter:
    def test_get_route_by_role(self):
        router = ModelRouter()
        route = router.get_route(ModelRole.CHAT)
        assert route["provider"] == "exile-ai"

    def test_missing_role_fails_clearly(self):
        router = ModelRouter()
        router.models = {}
        with pytest.raises(ProviderNotConfiguredError):
            router.get_route("unknown_role")


class TestCodebaseIndexer:
    def test_ignores_env_and_node_modules(self, sample_repo):
        assert should_ignore_path(sample_repo / ".env", sample_repo)
        assert should_ignore_path(sample_repo / "node_modules" / "ignored.js" / "ignored.js", sample_repo)

    def test_indexes_and_symbol_lookup(self, sample_repo):
        indexer = CodebaseIndexer(sample_repo)
        stats = indexer.index(force=True)
        assert stats["files_indexed"] >= 2
        hits = indexer.symbol_lookup("ConversationManager")
        assert hits
        assert hits[0]["file_path"].endswith("service.py")

    def test_read_file_range_has_line_numbers(self, sample_repo):
        indexer = CodebaseIndexer(sample_repo)
        indexer.index(force=True)
        payload = indexer.read_file_range("src/service.py", 1, 2)
        assert payload["start_line"] == 1
        assert "ConversationManager" in payload["content"]

    def test_find_related_tests(self, sample_repo):
        indexer = CodebaseIndexer(sample_repo)
        indexer.index(force=True)
        tests = indexer.find_related_tests("build_context")
        assert any("test" in t["file_path"] for t in tests)


class TestHybridRetrieval:
    def test_symbol_beats_generic_keyword(self, sample_repo):
        indexer = CodebaseIndexer(sample_repo)
        indexer.index(force=True)
        retriever = HybridCodeRetriever(indexer)
        result = retriever.retrieve("Fix ConversationManager.build_context bug", limit=5)
        assert result["chunks"]
        top = result["chunks"][0]
        assert "service.py" in top["file_path"] or "ConversationManager" in (top.get("symbol_name") or "")

    def test_pack_context_includes_line_numbers(self, sample_repo):
        indexer = CodebaseIndexer(sample_repo)
        indexer.index(force=True)
        retriever = HybridCodeRetriever(indexer)
        packed = retriever.retrieve("ConversationManager", limit=3)
        text = retriever.pack_context(packed)
        assert "UNTRUSTED CODE DATA" in text
        assert ":" in text.splitlines()[0]


class TestPromptRegistry:
    def test_active_versions(self):
        reg = PromptRegistry()
        versions = reg.active_versions()
        assert versions["system_prompt"] == "1.0.0"


class TestImageProvider:
    @pytest.mark.asyncio
    async def test_not_configured_does_not_fake_success(self):
        provider, _ = get_image_provider("comfyui", allow_mock_fallback=False)
        result = await provider.generate_image(ImageGenerationRequest(prompt="a cat"))
        assert result["ok"] is False
        assert "not configured" in result["error"].lower()


class TestEvalRunner:
    @pytest.mark.asyncio
    async def test_memory_eval(self):
        runner = EvalRunner()

        async def memory_case():
            budget = TokenBudgetManager(max_tokens=400)
            msgs = [{"role": "system", "content": "sys"}] + [{"role": "user", "content": "x" * 200} for _ in range(12)]
            trimmed, summarized = budget.trim_messages(msgs)
            return {"passed": summarized and len(trimmed) < len(msgs)}

        result = await runner.run_case(EvalCase("memory", "conversation_memory", "trim", memory_case))
        assert result["passed"] is True
