from __future__ import annotations

import pytest

from app.agents.planner_verifier import PlannerAgent, VerifierAgent
from app.db.models import create_db_engine
from app.orchestrator.core import Orchestrator, ReasoningEffort  # noqa: F401 — re-export
from app.tools.approvals import ToolApprovalStore
from app.tools.registry import RiskLevel, build_registry
from app.tools.sandbox import run_python_sandbox
from app.traces.logger import TraceLogger


class TestPythonSandbox:
    def test_runs_simple_code(self):
        result = run_python_sandbox("print(2 + 2)")
        assert result["exit_code"] == 0
        assert "4" in result["stdout"]

    def test_blocks_subprocess(self):
        result = run_python_sandbox("import subprocess\nsubprocess.run(['echo','hi'])")
        assert result["exit_code"] == 1
        assert "Blocked" in result.get("error", "")


class TestToolApprovals:
    def test_create_and_resolve(self, tmp_path, monkeypatch):
        db_path = tmp_path / "test.db"
        monkeypatch.setenv("XYLE_DATABASE_URL", f"sqlite:///{db_path}")
        monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
        from app import config
        from app.db.models import init_db

        config.settings = config.Settings()
        init_db()

        store = ToolApprovalStore()
        row = store.create_pending(
            conversation_id="c1",
            trace_id="t1",
            tool_name="run_python",
            tool_args={"code": "print(1)"},
            risk_level="execute",
        )
        assert row.status == "pending"
        resolved = store.resolve(row.id, True)
        assert resolved.status == "approved"


class TestOrchestratorApprovalFlow:
    def test_network_tool_pending_in_ask_mode(self, tmp_path, monkeypatch):
        db_path = tmp_path / "test.db"
        monkeypatch.setenv("XYLE_DATABASE_URL", f"sqlite:///{db_path}")
        monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
        from app import config
        from app.db.models import Conversation, SessionLocal, init_db

        config.settings = config.Settings()
        init_db()

        class FakeProvider:
            name = "fake"

            async def chat(self, messages, **kwargs):
                return "answer"

        orch = Orchestrator(provider=FakeProvider(), rag=None)
        with SessionLocal() as db:
            conv = Conversation(title="test")
            db.add(conv)
            db.commit()
            db.refresh(conv)
            cid = conv.id

        import asyncio

        result = asyncio.run(
            orch.run(
                conversation_id=cid,
                user_message="please do a web search for xyle docs",
                effort=ReasoningEffort.NORMAL,
                tool_mode="ask_before_tools",
            )
        )
        assert result.status == "pending_approval"
        assert any(p["tool"] == "web_search" for p in result.pending_tools)


class TestTraceExport:
    def test_export_jsonl(self, tmp_path, monkeypatch):
        db_path = tmp_path / "test.db"
        monkeypatch.setenv("XYLE_DATABASE_URL", f"sqlite:///{db_path}")
        monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
        from app import config
        from app.db.models import init_db

        config.settings = config.Settings()
        init_db()

        logger = TraceLogger()
        logger.log("test_event", {"foo": "bar"})
        out = logger.export_jsonl()
        assert out.exists()
        content = out.read_text(encoding="utf-8")
        assert "test_event" in content


class TestPostgresEngine:
    def test_sqlite_engine(self):
        engine = create_db_engine("sqlite:///./test.db")
        assert engine.url.drivername == "sqlite"

    def test_postgres_url_parses(self):
        engine = create_db_engine("postgresql+psycopg://user:pass@localhost/xyle")
        assert "postgresql" in engine.url.drivername


class TestPlannerVerifierMock:
    @pytest.mark.asyncio
    async def test_planner_returns_steps(self):
        class FakeProvider:
            name = "fake"

            async def chat(self, messages, **kwargs):
                return "1. Step one\n2. Step two"

        plan = await PlannerAgent().plan(FakeProvider(), "Build a RAG pipeline")
        assert len(plan["steps"]) >= 2

    @pytest.mark.asyncio
    async def test_verifier_parses_pass(self):
        class FakeProvider:
            name = "fake"

            async def chat(self, messages, **kwargs):
                return "PASS\nSUMMARY: Looks good\nISSUES: none"

        result = await VerifierAgent().verify(FakeProvider(), "answer", {"chunks": []})
        assert result["passed"] is True
