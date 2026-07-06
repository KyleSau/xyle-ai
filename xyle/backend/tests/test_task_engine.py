from __future__ import annotations

import asyncio
import json

import pytest

from app.db.models import Conversation, SessionLocal, init_db
from app.orchestrator.core import Orchestrator
from app.reasoning_effort import ReasoningEffort
from app.tasks.decomposer import TaskDecomposer, should_use_task_graph, _fallback_tasks
from app.tasks.engine import ReductionistTaskEngine
from app.tasks.schema import Task, TaskGraph, TaskStatus, VerificationMethod
from app.tasks.store import TaskStore
from app.tasks.verifier import TaskVerifierAgent
from app.tools.registry import build_registry


class FakeProvider:
    name = "fake"
    calls = 0

    async def chat(self, messages, **kwargs):
        self.calls += 1
        user = messages[-1]["content"]
        if "Break this goal" in user or "JSON array" in user:
            tasks = [
                {
                    "id": "T1",
                    "title": "Plan",
                    "description": "Plan the work",
                    "dependencies": [],
                    "success_criteria": ["Plan exists"],
                    "verification_method": "none",
                },
                {
                    "id": "T2",
                    "title": "Build",
                    "description": "Build the feature",
                    "dependencies": ["T1"],
                    "success_criteria": ["Feature built"],
                    "verification_method": "model_verifier",
                },
            ]
            return json.dumps(tasks)
        if "Verify whether" in user or "verify task" in user.lower():
            return "PASS\nCONFIDENCE: 0.9\nSUMMARY: Looks good\nISSUES: none\nFIXES: none"
        if "Restate the user goal" in messages[0]["content"]:
            return "Build a REST API with auth"
        return "Completed task output with concrete deliverable."

    async def complete(self, messages, **kwargs):
        from app.generation.metadata import GenerationMetadata

        text = await self.chat(messages, **kwargs)
        return text, GenerationMetadata()


class _FakeRouter:
    """Routes every role to the injected fake provider so orchestrator
    integration tests stay hermetic (no real LLM/network calls)."""

    def __init__(self, provider):
        self._provider = provider

    def get_chat_provider(self, role=None, model=None):
        return self._provider, "fake-model"


@pytest.fixture
def task_env(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    monkeypatch.setenv("XYLE_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
    from app import config

    config.settings = config.Settings()
    init_db()
    return config.settings


class TestShouldUseTaskGraph:
    def test_fast_skips(self):
        msg = "build implement create design refactor research analyze"
        assert should_use_task_graph(ReasoningEffort.FAST, msg) is False

    def test_deep_uses_for_complex(self):
        msg = "Please build and implement a new auth module with tests"
        assert should_use_task_graph(ReasoningEffort.DEEP, msg) is True

    def test_max_uses_for_moderate(self):
        msg = "Create a small utility function that parses dates from CSV files and handles edge cases"
        assert should_use_task_graph(ReasoningEffort.MAX, msg) is True


class TestTaskSchema:
    def test_fallback_tasks_have_success_criteria(self):
        tasks = _fallback_tasks("Build something big")
        assert len(tasks) == 3
        for task in tasks:
            assert task.success_criteria
            assert task.verification_method

    def test_ready_tasks_respects_dependencies(self):
        graph = TaskGraph(
            id="g1",
            parent_goal="goal",
            restated_goal="goal",
            tasks=[
                Task(id="T1", title="a", description="", parent_goal="g", status=TaskStatus.PASSED.value),
                Task(id="T2", title="b", description="", parent_goal="g", dependencies=["T1"]),
            ],
        )
        ready = graph.ready_tasks()
        assert len(ready) == 1
        assert ready[0].id == "T2"


class TestTaskDecomposer:
    def test_decompose_creates_graph(self, task_env):
        provider = FakeProvider()
        decomposer = TaskDecomposer(provider)
        graph = asyncio.run(decomposer.decompose("Build a REST API with authentication"))
        assert graph.restated_goal
        assert 2 <= len(graph.tasks) <= 10
        for task in graph.tasks:
            assert task.success_criteria
            assert task.verification_method


class TestVerifierAgent:
    def test_none_verification_passes(self):
        agent = TaskVerifierAgent()
        task = Task(id="T1", title="t", description="", parent_goal="g", verification_method="none")
        result = asyncio.run(agent.verify_task(FakeProvider(), task, "output", {}))
        assert result.passed is True

    def test_failed_verification(self, task_env):
        provider = FakeProvider()

        async def fail_verify(*args, **kwargs):
            return "FAIL\nCONFIDENCE: 0.1\nSUMMARY: Missing criteria\nISSUES: incomplete\nFIXES: add tests"

        provider.chat = fail_verify
        agent = TaskVerifierAgent()
        task = Task(
            id="T1",
            title="t",
            description="d",
            parent_goal="g",
            success_criteria=["Must pass"],
            verification_method="model_verifier",
        )
        result = asyncio.run(agent.verify_task(provider, task, "bad output", {}))
        assert result.passed is False
        assert result.issues


class TestTaskStore:
    def test_save_and_load_graph(self, task_env):
        store = TaskStore()
        graph = TaskGraph(
            id="g-test",
            parent_goal="goal",
            restated_goal="restated",
            tasks=_fallback_tasks("goal"),
        )
        store.save_graph(graph)
        loaded = store.load_graph("g-test")
        assert loaded is not None
        assert len(loaded.tasks) == 3

    def test_checkpoints_and_verifications(self, task_env):
        from app.tasks.schema import TaskCheckpoint, TaskVerificationResult
        import uuid

        graph_id = f"g-{uuid.uuid4().hex[:8]}"
        store = TaskStore()
        graph = TaskGraph(id=graph_id, parent_goal="g", restated_goal="g", tasks=_fallback_tasks("g"))
        store.save_graph(graph)
        store.save_checkpoint(
            graph_id,
            TaskCheckpoint(task_id="T1", task_title="Plan", result_summary="done"),
        )
        store.save_verification(
            graph_id,
            TaskVerificationResult(task_id="T1", passed=True, summary="ok"),
        )
        assert len(store.get_checkpoints(graph_id)) == 1
        assert len(store.get_verifications(graph_id)) == 1


class TestReductionistEngine:
    def test_engine_runs_and_creates_checkpoints(self, task_env):
        provider = FakeProvider()
        engine = ReductionistTaskEngine(provider=provider, registry=build_registry())
        result = asyncio.run(
            engine.run(
                goal="Build and implement a full REST API with authentication and tests",
                conversation_id="c1",
                trace_id="t1",
                effort=ReasoningEffort.DEEP,
            )
        )
        assert result.task_graph is not None
        assert len(result.task_graph.tasks) >= 2
        assert result.checkpoints
        assert result.verifications
        assert "Completed" in result.answer

    def test_context_minimization_uses_prior_summaries_only(self, task_env):
        provider = FakeProvider()
        captured = []

        async def capture_chat(messages, **kwargs):
            captured.append(messages)
            return await FakeProvider.chat(provider, messages, **kwargs)

        provider.chat = capture_chat
        engine = ReductionistTaskEngine(provider=provider, registry=build_registry())
        asyncio.run(
            engine.run(
                goal="Build and implement a complex data pipeline with migration",
                conversation_id="c1",
                trace_id="t1",
                effort=ReasoningEffort.MAX,
            )
        )
        task_msgs = [m for batch in captured for m in batch if m["role"] == "user" and "Task T" in m["content"]]
        assert task_msgs
        assert "Prior completed work" in task_msgs[0]["content"]


class TestOrchestratorIntegration:
    def test_deep_mode_creates_task_graph(self, task_env):
        provider = FakeProvider()
        orch = Orchestrator(provider=provider, rag=None, model_router=_FakeRouter(provider))
        with SessionLocal() as db:
            conv = Conversation(title="test")
            db.add(conv)
            db.commit()
            db.refresh(conv)
            cid = conv.id

        result = asyncio.run(
            orch.run(
                conversation_id=cid,
                user_message=(
                    "Research and analyze the competitive landscape for enterprise SaaS pricing, "
                    "synthesize findings across segments, validate assumptions with evidence, "
                    "and produce a phased recommendation document with milestones."
                ),
                effort=ReasoningEffort.DEEP,
            )
        )
        assert result.task_graph is not None
        assert result.task_checkpoints
        for task in result.task_graph["tasks"]:
            assert task["success_criteria"]
            assert task["verification_method"]

    def test_fast_mode_skips_task_graph(self, task_env):
        provider = FakeProvider()
        orch = Orchestrator(provider=provider, rag=None, model_router=_FakeRouter(provider))
        with SessionLocal() as db:
            conv = Conversation(title="test")
            db.add(conv)
            db.commit()
            db.refresh(conv)
            cid = conv.id

        result = asyncio.run(
            orch.run(
                conversation_id=cid,
                user_message="Build and implement a REST API with auth",
                effort=ReasoningEffort.FAST,
            )
        )
        assert result.task_graph is None

    def test_verification_retry_marks_failed(self, task_env):
        provider = FakeProvider()
        fail_count = {"n": 0}

        async def flaky_verify(messages, **kwargs):
            if "Verify whether" in messages[-1]["content"]:
                fail_count["n"] += 1
                return "FAIL\nCONFIDENCE: 0.2\nSUMMARY: Not good\nISSUES: bad\nFIXES: fix"
            return await FakeProvider.chat(provider, messages, **kwargs)

        provider.chat = flaky_verify
        engine = ReductionistTaskEngine(provider=provider, registry=build_registry())
        result = asyncio.run(
            engine.run(
                goal="Build and implement a large microservices architecture",
                conversation_id="c1",
                trace_id="t1",
                effort=ReasoningEffort.MAX,
            )
        )
        failed = [t for t in result.task_graph.tasks if t.status == TaskStatus.FAILED.value]
        assert failed or fail_count["n"] >= 2
