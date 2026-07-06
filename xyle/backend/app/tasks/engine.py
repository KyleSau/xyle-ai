from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.policy.engine import PolicyEngine
from app.providers.base import ModelProvider
from app.tasks.decomposer import TaskDecomposer, should_use_task_graph
from app.tasks.memory import ProjectMemory
from app.tasks.schema import Task, TaskCheckpoint, TaskGraph, TaskStatus
from app.tasks.store import TaskStore
from app.tasks.verifier import TaskVerifierAgent
from app.tools.registry import ToolRegistry


@dataclass
class TaskEngineResult:
    answer: str
    reasoning_summary: str
    task_graph: TaskGraph | None = None
    checkpoints: list[dict[str, Any]] = field(default_factory=list)
    verifications: list[dict[str, Any]] = field(default_factory=list)
    project_memory: dict[str, Any] = field(default_factory=dict)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    status: str = "complete"


class ReductionistTaskEngine:
    """Executes complex goals as small verified tasks with checkpoints."""

    def __init__(
        self,
        provider: ModelProvider,
        registry: ToolRegistry,
        policy: PolicyEngine | None = None,
        rag=None,
        trace_logger=None,
        store: TaskStore | None = None,
    ) -> None:
        self.provider = provider
        self.registry = registry
        self.policy = policy or PolicyEngine()
        self.rag = rag
        self.trace_logger = trace_logger
        self.store = store or TaskStore()
        self.decomposer = TaskDecomposer(provider)
        self.verifier = TaskVerifierAgent()

    async def run(
        self,
        *,
        goal: str,
        conversation_id: str,
        trace_id: str,
        effort: ReasoningEffort,
        model: str | None = None,
        tool_mode: str = "ask_before_tools",
    ) -> TaskEngineResult:
        memory = ProjectMemory(original_goal=goal)
        tool_calls: list[dict] = []
        total_tool_calls = 0

        graph = await self.decomposer.decompose(goal, model=model)
        graph.conversation_id = conversation_id
        graph.trace_id = trace_id
        self._log("task_graph_created", {"graph": graph.to_dict()}, conversation_id)

        checkpoints: list[dict] = []
        verifications: list[dict] = []

        while True:
            ready = graph.ready_tasks()
            if not ready:
                pending = [t for t in graph.tasks if t.status == TaskStatus.PENDING.value]
                if pending:
                    for t in pending:
                        t.status = TaskStatus.BLOCKED.value
                        t.failure_reason = "Blocked by dependency failure."
                        memory.add_blocker(f"{t.id}: dependency blocked")
                break

            task = ready[0]
            graph.active_task_id = task.id
            task.status = TaskStatus.RUNNING.value
            self.store.save_graph(graph)
            self._log("task_started", {"task": task.to_dict()}, conversation_id)

            context = self._build_task_context(task, memory, graph)
            output, task_tools = await self._execute_task(task, context, model=model, tool_mode=tool_mode)
            tool_calls.extend(task_tools)
            total_tool_calls += len(task_tools)

            if total_tool_calls > settings.task_max_total_tool_calls:
                task.status = TaskStatus.BLOCKED.value
                task.failure_reason = "Max total tool calls exceeded."
                memory.add_blocker(task.failure_reason)
                break

            evidence = {"retrieved_chunks": context.get("retrieved_chunks", []), "tool_calls": task_tools}
            verification = await self.verifier.verify_task(self.provider, task, output, evidence, model=model)
            verifications.append(verification.to_dict())
            self.store.save_verification(graph.id, verification)
            self._log("task_verification", verification.to_dict(), conversation_id)

            passed = verification.passed
            if not passed and task.retries < settings.task_max_retries_per_task:
                task.retries += 1
                task.status = TaskStatus.PENDING.value
                self._log("task_retry", {"task_id": task.id, "retry": task.retries}, conversation_id)
                continue

            if passed:
                task.status = TaskStatus.PASSED.value
                task.result_summary = output[:1500]
                memory.add_completed(task.id, task.title, task.result_summary)
                next_task = graph.ready_tasks()
                next_id = next_task[0].id if next_task else None
                cp = TaskCheckpoint(
                    task_id=task.id,
                    task_title=task.title,
                    tools_used=[t.get("tool") for t in task_tools],
                    result_summary=task.result_summary,
                    verification_result=verification.summary,
                    next_recommended_task=next_id,
                )
                checkpoints.append(cp.to_dict())
                self.store.save_checkpoint(graph.id, cp)
                self._log("task_checkpoint", cp.to_dict(), conversation_id)
            else:
                task.status = TaskStatus.FAILED.value
                task.failure_reason = "; ".join(verification.issues) or verification.summary
                memory.add_blocker(task.failure_reason)

            self.store.save_graph(graph)

        graph.status = "complete"
        graph.active_task_id = None
        self.store.save_graph(graph)

        final = await self._final_summary(graph, memory, model=model)
        reasoning = self._reasoning_summary(graph, checkpoints)

        return TaskEngineResult(
            answer=final,
            reasoning_summary=reasoning,
            task_graph=graph,
            checkpoints=checkpoints,
            verifications=verifications,
            project_memory=memory.to_dict(),
            tool_calls=tool_calls,
            status="complete",
        )

    def _build_task_context(self, task: Task, memory: ProjectMemory, graph: TaskGraph) -> dict[str, Any]:
        retrieved = []
        if self.rag and ("vector_search" in task.allowed_tools or task.required_context):
            query = " ".join(task.required_context) or task.description
            retrieved = self.rag.search(query, top_k=3)

        prior = memory.prior_summaries_text()
        return {
            "task": task.to_dict(),
            "parent_goal": graph.restated_goal,
            "prior_summaries": prior,
            "retrieved_chunks": retrieved,
            "constraints": task.success_criteria,
        }

    async def _execute_task(
        self,
        task: Task,
        context: dict[str, Any],
        *,
        model: str | None,
        tool_mode: str,
    ) -> tuple[str, list[dict]]:
        tool_observations: list[dict] = []
        chunks = context.get("retrieved_chunks", [])
        chunk_text = ""
        if chunks:
            chunk_text = "\n\n".join(
                self.policy.sanitize_external_content(c["text"][:800], c.get("filename", "doc"))
                for c in chunks[:3]
            )

        if "vector_search" in task.allowed_tools and self.rag:
            obs = self.registry.execute("vector_search", {"query": task.description, "top_k": 3}, {})
            tool_observations.append({"tool": "vector_search", "observation": obs})

        messages = [
            {
                "role": "system",
                "content": (
                    "Execute ONE small task only. Be concise and practical. "
                    "Do not solve the entire parent goal — only this task."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Parent goal: {context['parent_goal']}\n"
                    f"Task {task.id}: {task.title}\n"
                    f"Description: {task.description}\n"
                    f"Success criteria: {', '.join(task.success_criteria)}\n"
                    f"Prior completed work:\n{context['prior_summaries']}\n"
                    f"Relevant context:\n{chunk_text or 'None'}"
                ),
            },
        ]
        output = await self.provider.chat(
            messages,
            model=model,
            max_tokens=settings.max_output_tokens,
            stream=False,
        )
        text = output if isinstance(output, str) else ""
        task.tool_calls = tool_observations
        return text, tool_observations

    async def _final_summary(self, graph: TaskGraph, memory: ProjectMemory, model: str | None) -> str:
        completed = [t for t in graph.tasks if t.status == TaskStatus.PASSED.value]
        failed = [t for t in graph.tasks if t.status in {TaskStatus.FAILED.value, TaskStatus.BLOCKED.value}]
        lines = [f"Completed {len(completed)}/{len(graph.tasks)} tasks for: {graph.restated_goal}", ""]
        for t in completed:
            lines.append(f"✓ {t.id} {t.title}: {t.result_summary[:300] if t.result_summary else 'done'}")
        for t in failed:
            lines.append(f"✗ {t.id} {t.title}: {t.failure_reason or 'failed'}")
        if memory.current_blockers:
            lines.append("\nBlockers: " + "; ".join(memory.current_blockers[:3]))
        return "\n".join(lines)

    def _reasoning_summary(self, graph: TaskGraph, checkpoints: list[dict]) -> str:
        passed = sum(1 for t in graph.tasks if t.status == TaskStatus.PASSED.value)
        return f"I decomposed the goal into {len(graph.tasks)} tasks, completed {passed}, saved {len(checkpoints)} checkpoints."

    def _log(self, event_type: str, payload: dict, conversation_id: str) -> None:
        if self.trace_logger:
            self.trace_logger.log(event_type, payload, conversation_id)
