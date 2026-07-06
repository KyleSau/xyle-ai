from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from app.agents.planner_verifier import PlannerAgent, VerifierAgent
from app.config import settings
from app.conversation.manager import ContextBuilder, ConversationManager
from app.policy.engine import PolicyEngine
from app.providers.base import ModelProvider, get_provider
from app.reasoning_effort import ReasoningEffort
from app.code_agent import BuildVerifiedCodeAgent, should_use_code_agent
from app.tasks.decomposer import should_use_task_graph
from app.tasks.engine import ReductionistTaskEngine
from app.tools.approvals import ToolApprovalStore
from app.tools.registry import ToolRegistry, build_registry
from app.router.model_router import ModelRole, ModelRouter
from app.context.debugger import ContextDebugger
from app.prompts.registry import PromptRegistry
from app.codebase.retrieval import HybridCodeRetriever
from app.generation.config import build_generation_config, check_model_variant
from app.generation.metadata import GenerationMetadata
from app.generation.modes import (
    build_mode_system_extensions,
    detect_response_depth,
    detect_response_mode,
    should_retry_short_answer,
)


@dataclass
class OrchestratorResult:
    answer: str
    reasoning_summary: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    context_debug: dict[str, Any] = field(default_factory=dict)
    trace_id: str = ""
    status: str = "complete"
    pending_tools: list[dict[str, Any]] = field(default_factory=list)
    plan: dict[str, Any] | None = None
    verification: dict[str, Any] | None = None
    task_graph: dict[str, Any] | None = None
    task_checkpoints: list[dict[str, Any]] = field(default_factory=list)
    task_verifications: list[dict[str, Any]] = field(default_factory=list)
    project_memory: dict[str, Any] | None = None
    code_agent: dict[str, Any] | None = None
    generation: dict[str, Any] = field(default_factory=dict)


@dataclass
class _RunState:
    conversation_id: str
    user_message: str
    trace_id: str
    effort: ReasoningEffort
    tool_mode: str
    model: str | None
    route: dict[str, Any]
    retrieved: list[dict]
    ctx: Any
    response_depth: str = "detailed"
    response_mode: str = "general"
    auto_detected_mode: str | None = None
    reasoning_parts: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    code_chunks: list[dict] = field(default_factory=list)
    resolved_model: str = ""
    plan: dict | None = None
    verification: dict | None = None


def _reasoning_from_pipeline(pres) -> str:
    """Build a concise, user-safe reasoning summary from pipeline stages.

    Never exposes the private plan or critique content — only that the steps ran.
    """
    bits: list[str] = []
    if "plan" in pres.stages:
        bits.append("planned the answer privately")
    if "critique" in pres.stages:
        bits.append("reviewed a draft for gaps")
    if pres.revised:
        bits.append("revised it for completeness")
    if not bits:
        return "I drafted and quality-checked the answer."
    return "I " + ", ".join(bits) + "."


class Orchestrator:
    def __init__(
        self,
        provider: ModelProvider | None = None,
        policy: PolicyEngine | None = None,
        rag=None,
        registry: ToolRegistry | None = None,
        trace_logger=None,
        model_router: ModelRouter | None = None,
        context_debugger: ContextDebugger | None = None,
        prompt_registry: PromptRegistry | None = None,
        code_retriever: HybridCodeRetriever | None = None,
    ) -> None:
        self.model_router = model_router or ModelRouter()
        self.context_debugger = context_debugger or ContextDebugger()
        self.prompts = prompt_registry or PromptRegistry()
        self.code_retriever = code_retriever or HybridCodeRetriever()
        self.provider = provider or get_provider()
        self.policy = policy or PolicyEngine()
        self.rag = rag
        self.registry = registry or build_registry(
            rag_search=(lambda q, k=5: {"chunks": self.rag.search(q, k)}) if self.rag else None
        )
        self.conversations = ConversationManager()
        self.context_builder = ContextBuilder(self.policy)
        self.approvals = ToolApprovalStore()
        self.planner = PlannerAgent()
        self.verifier = VerifierAgent()
        self.trace_logger = trace_logger
        self._last_generation: dict[str, Any] = {}

    def _resolve_chat_provider(self, model: str | None, role: ModelRole = ModelRole.CHAT):
        provider, resolved = self.model_router.get_chat_provider(role, model=model)
        return provider, resolved

    def route(self, effort: ReasoningEffort) -> dict[str, Any]:
        routes = {
            ReasoningEffort.FAST: {"use_rag": False, "use_tools": False, "plan": False, "verify": False},
            ReasoningEffort.NORMAL: {"use_rag": True, "use_tools": True, "plan": False, "verify": False},
            ReasoningEffort.DEEP: {"use_rag": True, "use_tools": True, "plan": True, "verify": True},
            ReasoningEffort.MAX: {"use_rag": True, "use_tools": True, "plan": True, "verify": True, "multi_step": True},
        }
        return routes[effort]

    def _propose_tools(self, state: _RunState) -> list[dict[str, Any]]:
        proposed = []
        if state.route["use_rag"] and state.retrieved:
            proposed.append({"tool": "vector_search", "args": {"query": state.user_message, "top_k": 5}, "risk_level": "read"})
        msg = state.user_message.lower()
        if "python" in msg or "run code" in msg or "execute" in msg:
            proposed.append({"tool": "run_python", "args": {"code": "# extract from user message in production"}, "risk_level": "execute"})
        if "search the web" in msg or "web search" in msg:
            proposed.append({"tool": "web_search", "args": {"query": state.user_message}, "risk_level": "network"})
        return proposed

    def _needs_approval(self, tool_name: str, risk_level: str, tool_mode: str, auto_approve: bool) -> bool:
        if tool_mode == "tools_off":
            return True
        spec = self.registry.get(tool_name)
        if not spec:
            return True
        decision = self.policy.check_tool_call(tool_name, risk_level, tool_mode)
        if not decision.allowed:
            return True
        if auto_approve:
            return False
        if spec.approval_required or "approval_required" in decision.flags:
            return True
        if tool_mode == "ask_before_tools" and risk_level not in {"safe", "read"}:
            return True
        return False

    def _execute_tool(self, tool_name: str, args: dict, state: _RunState) -> dict[str, Any]:
        from app.config import settings

        obs = self.registry.execute(
            tool_name,
            args,
            {"sandbox_timeout": settings.sandbox_timeout, "conversation_id": state.conversation_id},
        )
        record = {"tool": tool_name, "args": args, "observation": obs, "status": "executed"}
        state.tool_calls.append(record)
        self.context_debugger.record_tools(state.trace_id, called=record)
        self.conversations.add_message(
            state.conversation_id,
            "tool",
            str(obs)[:4000],
            meta={"tool_name": tool_name, "trace_id": state.trace_id},
        )
        if self.trace_logger:
            self.trace_logger.log("tool_call", record, state.conversation_id)
        return record

    async def _prepare_state(
        self,
        *,
        conversation_id: str,
        user_message: str,
        effort: ReasoningEffort,
        tool_mode: str,
        model: str | None,
        response_depth: str = "detailed",
        response_mode: str = "general",
        response_modifier: str | None = None,
    ) -> _RunState | OrchestratorResult:
        trace_id = str(uuid.uuid4())
        route = self.route(effort)
        policy_check = self.policy.check_user_request(user_message)
        if not policy_check.allowed:
            return OrchestratorResult(
                answer=f"Request blocked: {policy_check.reason}",
                reasoning_summary="Policy blocked the request.",
                trace_id=trace_id,
                status="blocked",
            )

        history = self.conversations.get_messages(conversation_id)
        retrieved = self.rag.search(user_message, top_k=5) if route["use_rag"] and self.rag else []

        code_chunks: list[dict] = []
        retrieval_reasons: list[str] = []
        if should_use_code_agent(user_message, effort) or any(k in user_message.lower() for k in ("code", "function", "class", "module", "bug", "error")):
            try:
                packed = self.code_retriever.retrieve(user_message, limit=8)
                code_chunks = packed.get("chunks", [])
                retrieval_reasons = packed.get("reasons", [])
            except Exception:
                code_chunks = []

        chat_provider, resolved_model = self._resolve_chat_provider(model)
        self.provider = chat_provider

        effective_mode, auto_mode = detect_response_mode(user_message, response_mode)
        response_depth = detect_response_depth(user_message, response_depth)

        snap = self.context_debugger.start(
            conversation_id=conversation_id,
            provider=chat_provider.name,
            model=resolved_model,
            model_role=ModelRole.CHAT.value,
            reasoning_effort=effort.value,
            trace_id=trace_id,
        )
        self.context_debugger.record_prompt_versions(trace_id, self.prompts.active_versions())
        self.context_debugger.record_retrieval(
            trace_id,
            rag_chunks=retrieved,
            code_chunks=code_chunks,
            reasons=retrieval_reasons,
        )
        self.context_debugger.record_tools(trace_id, available=[t.name for t in self.registry.list_tools()])

        ctx = self.context_builder.build(
            conversation_messages=history,
            current_user_message=user_message,
            retrieved_chunks=retrieved,
            code_context=self.code_retriever.pack_context({"chunks": code_chunks}) if code_chunks else "",
            provider=chat_provider.name,
            model=resolved_model,
            system_extensions=build_mode_system_extensions(
                response_depth=response_depth,
                response_mode=effective_mode,
                modifier=response_modifier,
            ),
        )
        self.context_debugger.record_messages(trace_id, ctx.messages)
        return _RunState(
            conversation_id=conversation_id,
            user_message=user_message,
            trace_id=trace_id,
            effort=effort,
            tool_mode=tool_mode,
            model=model,
            route=route,
            retrieved=retrieved,
            ctx=ctx,
            code_chunks=code_chunks,
            resolved_model=resolved_model,
            response_depth=response_depth,
            response_mode=effective_mode,
            auto_detected_mode=auto_mode,
        )

    async def run(
        self,
        *,
        conversation_id: str,
        user_message: str,
        effort: ReasoningEffort = ReasoningEffort.NORMAL,
        tool_mode: str = "ask_before_tools",
        model: str | None = None,
        auto_approve_tools: bool = False,
        response_depth: str = "detailed",
        response_mode: str = "general",
        response_modifier: str | None = None,
        temperature: float | None = None,
    ) -> OrchestratorResult:
        prepared = await self._prepare_state(
            conversation_id=conversation_id,
            user_message=user_message,
            effort=effort,
            tool_mode=tool_mode,
            model=model,
            response_depth=response_depth,
            response_mode=response_mode,
            response_modifier=response_modifier,
        )
        if isinstance(prepared, OrchestratorResult):
            return prepared
        state = prepared

        if settings.code_agent_auto_route and should_use_code_agent(state.user_message, state.effort):
            return await self._run_code_agent(state, auto_approve_tools)

        if should_use_task_graph(state.effort, state.user_message):
            return await self._run_task_engine(state)

        if state.route["plan"]:
            state.plan = await self.planner.plan(
                self.provider,
                state.user_message,
                model=state.model,
                context_hint=f"{len(state.retrieved)} retrieved chunks",
            )
            state.reasoning_parts.append(state.plan["summary"])

        pending_tools: list[dict[str, Any]] = []
        if state.route["use_tools"] and state.tool_mode != "tools_off":
            if state.retrieved:
                state.reasoning_parts.append("I checked the uploaded documents.")
            for proposal in self._propose_tools(state):
                tool_name = proposal["tool"]
                args = proposal["args"]
                risk = proposal["risk_level"]
                if self._needs_approval(tool_name, risk, state.tool_mode, auto_approve_tools):
                    row = self.approvals.create_pending(
                        conversation_id=state.conversation_id,
                        trace_id=state.trace_id,
                        tool_name=tool_name,
                        tool_args=args,
                        risk_level=risk,
                    )
                    pending_tools.append(
                        {
                            "id": row.id,
                            "tool": tool_name,
                            "args": args,
                            "risk_level": risk,
                            "status": "pending",
                        }
                    )
                else:
                    self._execute_tool(tool_name, args, state)

        if pending_tools and state.tool_mode in {"ask_before_tools", "autonomous_with_approval"}:
            self.conversations.add_message(state.conversation_id, "user", state.user_message)
            if self.trace_logger:
                self.trace_logger.log(
                    "pending_tool_approval",
                    {"pending_tools": pending_tools, "message": state.user_message},
                    state.conversation_id,
                )
            return OrchestratorResult(
                answer="Some tools require your approval before I can continue.",
                reasoning_summary="Waiting for tool approval.",
                tool_calls=state.tool_calls,
                citations=self._citations(state),
                context_debug=self._debug(state),
                trace_id=state.trace_id,
                status="pending_approval",
                pending_tools=pending_tools,
                plan=state.plan,
            )

        return await self._finalize(state, temperature=temperature)

    async def resume_after_approval(
        self,
        *,
        conversation_id: str,
        trace_id: str,
        approvals: list[dict[str, Any]],
        effort: ReasoningEffort = ReasoningEffort.NORMAL,
        tool_mode: str = "ask_before_tools",
        model: str | None = None,
    ) -> OrchestratorResult:
        """Execute approved tools and complete the turn."""
        history = self.conversations.get_messages(conversation_id)
        user_messages = [m for m in history if m.role == "user"]
        if not user_messages:
            return OrchestratorResult(answer="No conversation to resume.", reasoning_summary="", status="error")
        user_message = user_messages[-1].content

        prepared = await self._prepare_state(
            conversation_id=conversation_id,
            user_message=user_message,
            effort=effort,
            tool_mode=tool_mode,
            model=model,
        )
        if isinstance(prepared, OrchestratorResult):
            return prepared
        state = prepared
        state.trace_id = trace_id

        for item in approvals:
            approval_id = item["id"]
            approved = item.get("approved", False)
            row = self.approvals.resolve(approval_id, approved)
            if not row or not approved:
                continue
            self._execute_tool(row.tool_name, row.tool_args, state)

        return await self._finalize(state, skip_user_save=True)

    @staticmethod
    def _verification_block(result) -> str:
        """Definition-of-Done block: honestly report which checks actually ran."""
        results = result.validation_results
        if not results:
            return (
                "Verification:\n"
                "- (none): no verification command available — the build was NOT confirmed."
            )
        lines = ["Verification:"]
        for vr in results:
            if vr.get("unavailable"):
                state = f"skipped ({vr.get('output_summary') or 'unavailable'})"
            else:
                state = "passed" if vr.get("passed") else "failed"
            duration = vr.get("duration_ms")
            secs = f" [{duration / 1000:.1f}s]" if duration else ""
            lines.append(f"- {vr.get('command')}: {state}{secs}")
        return "\n".join(lines)

    async def _run_code_agent(self, state: _RunState, auto_approve_tools: bool) -> OrchestratorResult:
        agent = BuildVerifiedCodeAgent(
            provider=self.provider,
            trace_logger=self.trace_logger,
        )
        result = await agent.run(
            goal=state.user_message,
            conversation_id=state.conversation_id,
            model=state.model,
            auto_approve_patches=auto_approve_tools,
        )
        payload = result.to_dict()
        verification_block = self._verification_block(result)
        if result.status == "passed":
            answer = f"{result.summary}\n\nCode changes applied and validation passed.\n\n{verification_block}"
        elif result.status == "blocked":
            answer = (
                f"{result.summary}\n\nTask blocked — validation unavailable or approval required. "
                "I cannot claim the code builds.\n\n"
                f"{verification_block}"
            )
        else:
            answer = f"{result.summary}\n\nValidation did not pass after retries.\n\n{verification_block}"

        self.conversations.add_message(state.conversation_id, "user", state.user_message)
        self.conversations.add_message(
            state.conversation_id,
            "assistant",
            answer,
            reasoning_summary="Build-verified CodeAgent loop completed.",
            meta={"code_agent": payload},
        )

        if self.trace_logger:
            self.trace_logger.log("code_agent_complete", payload, state.conversation_id)

        return OrchestratorResult(
            answer=answer,
            reasoning_summary="Build-verified CodeAgent loop completed.",
            tool_calls=[],
            citations=self._citations(state),
            context_debug={**self._debug(state), "code_agent": True},
            trace_id=state.trace_id,
            status=result.status,
            code_agent=payload,
        )

    async def _run_task_engine(self, state: _RunState) -> OrchestratorResult:
        engine = ReductionistTaskEngine(
            provider=self.provider,
            registry=self.registry,
            policy=self.policy,
            rag=self.rag,
            trace_logger=self.trace_logger,
        )
        result = await engine.run(
            goal=state.user_message,
            conversation_id=state.conversation_id,
            trace_id=state.trace_id,
            effort=state.effort,
            model=state.model,
            tool_mode=state.tool_mode,
        )

        final_check = self.policy.check_final_answer(result.answer)
        answer = result.answer if final_check.allowed else "I cannot send that response because it may contain sensitive data."

        self.conversations.add_message(state.conversation_id, "user", state.user_message)
        self.conversations.add_message(
            state.conversation_id,
            "assistant",
            answer,
            reasoning_summary=result.reasoning_summary,
            meta={
                "task_graph": result.task_graph.to_dict() if result.task_graph else None,
                "task_checkpoints": result.checkpoints,
                "task_verifications": result.verifications,
                "project_memory": result.project_memory,
                "tool_calls": result.tool_calls,
            },
        )

        if self.trace_logger:
            self.trace_logger.log(
                "task_engine_complete",
                {
                    "answer": answer,
                    "reasoning_summary": result.reasoning_summary,
                    "task_graph_id": result.task_graph.id if result.task_graph else None,
                    "checkpoints": len(result.checkpoints),
                },
                state.conversation_id,
            )

        return OrchestratorResult(
            answer=answer,
            reasoning_summary=result.reasoning_summary,
            tool_calls=result.tool_calls,
            citations=self._citations(state),
            context_debug={
                **self._debug(state),
                "task_engine": True,
                "task_count": len(result.task_graph.tasks) if result.task_graph else 0,
            },
            trace_id=state.trace_id,
            status=result.status,
            task_graph=result.task_graph.to_dict() if result.task_graph else None,
            task_checkpoints=result.checkpoints,
            task_verifications=result.verifications,
            project_memory=result.project_memory,
        )

    async def _finalize(
        self,
        state: _RunState,
        skip_user_save: bool = False,
        temperature: float | None = None,
    ) -> OrchestratorResult:
        from app.config import settings as app_settings
        from app.llm.response_pipeline import deliberate, settings_for_mode

        model_name = state.resolved_model or state.model or ""
        model_warnings = check_model_variant(model_name)
        pipeline_mode = self._pipeline_mode_for(state)
        settings = settings_for_mode(pipeline_mode)
        if not getattr(app_settings, "response_pipeline_enabled", True):
            pipeline_mode = "fast"

        if pipeline_mode == "fast":
            gen_config = build_generation_config(
                response_depth=state.response_depth,
                temperature=temperature,
                stream=False,
            )
            answer, gen_meta = await self.provider.complete(
                state.ctx.messages,
                model=model_name,
                gen_config=gen_config,
            )
            final = answer if isinstance(answer, str) else ""
            gen_meta.response_depth = state.response_depth
            gen_meta.response_mode = state.response_mode
            gen_meta.auto_detected_mode = state.auto_detected_mode
            gen_meta.model_warnings = model_warnings
            gen_meta.char_count = len(final)
            generation_dict = gen_meta.to_dict()
            generation_dict["pipeline"] = {"pipeline_mode": "fast", "stages": ["draft"]}
        else:
            pres = await deliberate(
                self.provider,
                base_messages=list(state.ctx.messages),
                user_message=state.user_message,
                response_depth=state.response_depth,
                response_mode=state.response_mode,
                pipeline_mode=pipeline_mode,
                model=model_name,
                temperature=temperature,
                settings=settings,
                web_used=False,
                has_citations=bool(state.retrieved),
            )
            final = pres.final_answer
            generation_dict = dict(pres.generation or {})
            generation_dict["response_depth"] = state.response_depth
            generation_dict["response_mode"] = state.response_mode
            generation_dict["auto_detected_mode"] = state.auto_detected_mode
            generation_dict["model_warnings"] = model_warnings
            generation_dict["char_count"] = len(final)
            generation_dict["short_answer_retry"] = pres.revised
            generation_dict["pipeline"] = pres.to_dict()
            if pres.stages:
                state.reasoning_parts.append(_reasoning_from_pipeline(pres))

        from app.generation.think_split import strip_think_tags

        final = strip_think_tags(final)
        generation_dict["char_count"] = len(final)

        evidence = {"retrieved_chunks": state.retrieved, "tool_calls": state.tool_calls}
        if state.route["verify"]:
            state.verification = await self.verifier.verify(
                self.provider,
                final,
                evidence,
                model=state.model,
                task=state.user_message,
            )
            state.reasoning_parts.append(state.verification["summary"])
            if not state.verification["passed"] and state.verification["issues"]:
                final += "\n\nNote: " + "; ".join(state.verification["issues"])

        final_check = self.policy.check_final_answer(final)
        if not final_check.allowed:
            final = "I cannot send that response because it may contain sensitive data."

        generation_dict["char_count"] = len(final)
        citations = self._citations(state)
        reasoning_summary = " ".join(state.reasoning_parts) if state.reasoning_parts else "I used recent conversation context."

        if not skip_user_save:
            self.conversations.add_message(state.conversation_id, "user", state.user_message)
        self.conversations.add_message(
            state.conversation_id,
            "assistant",
            final,
            reasoning_summary=reasoning_summary,
            meta={"citations": citations, "tool_calls": state.tool_calls, "plan": state.plan, "verification": state.verification, "generation": generation_dict},
        )

        if self.trace_logger:
            debug_payload = self._debug(state)
            self.trace_logger.log(
                "chat_complete",
                {
                    "answer": final,
                    "reasoning_summary": reasoning_summary,
                    "tool_calls": state.tool_calls,
                    "context_debug": debug_payload,
                    "plan": state.plan,
                    "verification": state.verification,
                    "prompt_versions": self.prompts.active_versions(),
                },
                state.conversation_id,
            )

        return OrchestratorResult(
            answer=final,
            reasoning_summary=reasoning_summary,
            tool_calls=state.tool_calls,
            citations=citations,
            context_debug=self._debug(state),
            trace_id=state.trace_id,
            status="complete",
            plan=state.plan,
            verification=state.verification,
            generation=generation_dict,
        )

    def _pipeline_mode_for(self, state: _RunState) -> str:
        if state.effort == ReasoningEffort.FAST or state.response_depth == "concise":
            return "fast"
        if state.response_depth == "balanced":
            return "normal"
        if state.response_depth == "deep_dive" or state.effort == ReasoningEffort.MAX:
            return "deep_reasoning"
        if state.response_mode in {"coding", "troubleshooting", "recipe", "tutor", "research"}:
            return state.response_mode
        return "detailed"

    def _citations(self, state: _RunState) -> list[dict[str, Any]]:
        return [
            {
                "filename": c.get("filename"),
                "chunk_index": c.get("chunk_index"),
                "page_number": c.get("page_number"),
            }
            for c in state.ctx.retrieved_chunks
        ]

    def _debug(self, state: _RunState) -> dict[str, Any]:
        base = {
            "included_message_count": state.ctx.included_message_count,
            "estimated_tokens": state.ctx.estimated_tokens,
            "summarization_used": state.ctx.summarization_used,
            "retrieved_memories": state.ctx.retrieved_memories,
            "retrieved_chunks": state.ctx.retrieved_chunks,
            "retrieved_code_chunks": state.code_chunks,
            "provider": state.ctx.provider,
            "model": state.resolved_model or state.ctx.model,
            "model_role": ModelRole.CHAT.value,
            "effort": state.effort.value,
            "tool_mode": state.tool_mode,
            "tools_called": state.tool_calls,
            "prompt_versions": self.prompts.active_versions(),
        }
        snap = self.context_debugger.finalize(state.trace_id)
        if snap:
            base["context_snapshot"] = snap
        return base

    async def stream_cpp_verified(
        self,
        *,
        conversation_id: str,
        user_message: str,
        effort: ReasoningEffort = ReasoningEffort.NORMAL,
        model: str | None = None,
        temperature: float | None = None,
        response_depth: str = "detailed",
    ):
        """Stream a C++ answer that is actually compiled and repaired until it builds."""
        from app.cpp_verify import CppVerifyService

        chat_provider, resolved_model = self._resolve_chat_provider(model)
        self.provider = chat_provider
        depth = detect_response_depth(user_message, response_depth)
        enable_thinking = effort in {ReasoningEffort.NORMAL, ReasoningEffort.DEEP, ReasoningEffort.MAX}
        service = CppVerifyService(chat_provider, self.conversations, model=resolved_model or model)
        async for event in service.stream(
            conversation_id=conversation_id,
            user_message=user_message,
            temperature=temperature,
            response_depth=depth,
            enable_thinking=enable_thinking,
        ):
            yield event
        self._last_generation = service.generation or {}

    async def stream(
        self,
        *,
        conversation_id: str,
        user_message: str,
        effort: ReasoningEffort = ReasoningEffort.NORMAL,
        tool_mode: str = "ask_before_tools",
        model: str | None = None,
        temperature: float | None = None,
        response_depth: str = "detailed",
        response_mode: str = "general",
        response_modifier: str | None = None,
        enable_two_pass: bool | None = None,
        rag_enabled: bool | None = None,
        web_search_mode: str = "auto",
    ):
        import time

        from app.config import settings as app_settings
        from app.web_search.citations import citations_used_in_answer
        from app.web_search.decision import should_use_web_search
        from app.web_search.service import run_bounded_web_search

        route = self.route(effort)
        effective_mode, auto_mode = detect_response_mode(user_message, response_mode)
        response_depth = detect_response_depth(user_message, response_depth)
        history = self.conversations.get_messages(conversation_id)
        web_meta: dict[str, Any] = {"used": False, "mode": web_search_mode}
        web_extensions: list[str] = []
        retrieval_result = None

        conversation_context = " ".join(
            m.content for m in history[-6:] if getattr(m, "role", "") in {"user", "assistant"}
        ) if history else ""

        if getattr(app_settings, "retrieval_router_enabled", True):
            from app.retrieval.coordinator import RetrievalCoordinator

            yield {"type": "retrieval", "phase": "started", "message": "Planning retrieval…"}
            try:
                coordinator = RetrievalCoordinator(rag=self.rag)
                retrieval_result = await coordinator.run(
                    user_message=user_message,
                    conversation_context=conversation_context,
                    web_search_mode=web_search_mode,
                )
                decision = retrieval_result.decision
                ev = retrieval_result.evidence
                web_extensions = list(retrieval_result.system_extensions)
                yield {
                    "type": "retrieval",
                    "phase": "decision",
                    "message": decision.reason,
                    "decision": decision.to_dict(),
                }
                yield {
                    "type": "retrieval",
                    "phase": "evidence",
                    "message": "Retrieval complete",
                    "evidence": ev.to_dict(),
                }
                # Only validated, real sources surface to the user.
                valid_sources = retrieval_result.valid_sources
                web_meta = {
                    "used": bool(valid_sources),
                    "mode": web_search_mode,
                    "provider": retrieval_result.provider,
                    "mockActive": retrieval_result.mock_active,
                    "searchUnavailable": retrieval_result.search_unavailable,
                    "queries": decision.searchQueries,
                    "results_count": len(valid_sources),
                    "pages_read": retrieval_result.pages_read,
                    "sources": [
                        {"id": s.get("url"), "url": s.get("url"), "title": s.get("title"),
                         "sourceName": s.get("domain"), "snippet": "", "publishedAt": None}
                        for s in valid_sources
                    ],
                    "retrieval": retrieval_result.to_meta(),
                }
            except Exception as exc:
                yield {"type": "retrieval", "phase": "error", "message": f"Retrieval failed: {exc}"}
        elif app_settings.web_search_enabled and should_use_web_search(
            user_message, conversation_context, mode=web_search_mode
        ):
            yield {"type": "web_search", "phase": "started", "message": "Searching web…"}
            try:
                evidence = await run_bounded_web_search(user_message)
                web_meta = {
                    "used": True,
                    "mode": web_search_mode,
                    "provider": evidence.provider,
                    "queries": evidence.queries_used,
                    "results_count": len(evidence.results),
                    "pages_read": len(evidence.pages_read),
                    "fetch_errors": evidence.fetch_errors,
                    "sources": [r.model_dump() for r in evidence.results],
                    "pages": evidence.pages_read,
                }
                yield {
                    "type": "web_search",
                    "phase": "queries",
                    "message": f"Searching: {', '.join(evidence.queries_used[:3])}",
                    "queries": evidence.queries_used,
                }
                yield {
                    "type": "web_search",
                    "phase": "sources",
                    "message": f"Found {len(evidence.results)} sources, read {len(evidence.pages_read)} pages",
                    "sources": web_meta["sources"],
                }
                web_extensions = [evidence.evidence_pack]
            except Exception as exc:
                web_meta = {"used": True, "mode": web_search_mode, "error": str(exc)}
                yield {"type": "web_search", "phase": "error", "message": f"Web search failed: {exc}"}

        extensions = build_mode_system_extensions(
            response_depth=response_depth,
            response_mode=effective_mode,
            modifier=response_modifier,
        ) + web_extensions
        gen_config = build_generation_config(
            response_depth=response_depth,
            temperature=temperature,
            stream=True,
            enable_thinking=effort in {ReasoningEffort.NORMAL, ReasoningEffort.DEEP, ReasoningEffort.MAX},
        )

        chat_provider, resolved_model = self._resolve_chat_provider(model)
        self.provider = chat_provider
        model_name = resolved_model or model or ""
        model_warnings = check_model_variant(model_name)

        use_rag = route["use_rag"] if rag_enabled is None else rag_enabled
        if retrieval_result is not None:
            # The retrieval coordinator already handled local/file retrieval.
            retrieved = list(retrieval_result.local_chunks)
            if not retrieved and use_rag and self.rag:
                retrieved = self.rag.search(user_message, top_k=5)
        else:
            retrieved = self.rag.search(user_message, top_k=5) if use_rag and self.rag else []

        ctx = self.context_builder.build(
            conversation_messages=history,
            current_user_message=user_message,
            retrieved_chunks=retrieved,
            provider=chat_provider.name,
            model=model_name,
            system_extensions=extensions,
        )

        from app.llm.response_pipeline import (
            build_final_messages,
            critique_draft,
            make_plan,
            revise_draft,
            settings_for_mode,
        )
        from app.llm.quality_gate import evaluate_quality

        pipeline_mode = self._stream_pipeline_mode(effort, response_depth, effective_mode)
        if not getattr(app_settings, "response_pipeline_enabled", True):
            pipeline_mode = "fast"
        delib = settings_for_mode(pipeline_mode)

        messages = list(ctx.messages)
        legacy_two_pass = enable_two_pass if enable_two_pass is not None else response_depth == "deep_dive"
        do_plan = delib.enable_private_planning or (legacy_two_pass and response_depth in {"detailed", "deep_dive"})
        plan_text = ""
        if do_plan:
            yield {"type": "status", "phase": "planning", "message": "Planning answer…"}
            try:
                plan_text = await make_plan(
                    chat_provider, base_messages=messages, user_message=user_message,
                    model=model_name, temperature=temperature,
                )
                messages = build_final_messages(messages, user_message, plan_text)
            except Exception:
                plan_text = ""

        self.conversations.add_message(conversation_id, "user", user_message)
        started = time.perf_counter()
        chunks: list[str] = []
        stream_iter = await chat_provider.chat(
            messages,
            model=model_name,
            gen_config=gen_config,
        )
        from app.generation.think_split import ThinkSplitter

        splitter = ThinkSplitter()

        def _emit(text: str) -> list[dict[str, str]]:
            events: list[dict[str, str]] = []
            for kind, seg in splitter.feed(text):
                if not seg:
                    continue
                if kind == "thinking":
                    events.append({"type": "thinking", "content": seg})
                else:
                    chunks.append(seg)
                    events.append({"type": "token", "content": seg})
            return events

        if isinstance(stream_iter, str):
            for event in _emit(stream_iter):
                yield event
        else:
            async for piece in stream_iter:
                if hasattr(piece, "kind"):
                    # Native provider thinking field passes straight through.
                    if piece.kind == "thinking":
                        if piece.text:
                            yield {"type": "thinking", "content": piece.text}
                        continue
                    for event in _emit(piece.text):
                        yield event
                else:
                    for event in _emit(piece):
                        yield event

        # Flush any text held back across chunk boundaries.
        for kind, seg in splitter.flush():
            if not seg:
                continue
            if kind == "thinking":
                yield {"type": "thinking", "content": seg}
            else:
                chunks.append(seg)
                yield {"type": "token", "content": seg}

        final = "".join(chunks)
        meta: GenerationMetadata = getattr(chat_provider, "last_stream_metadata", None) or GenerationMetadata()
        meta.response_depth = response_depth
        meta.response_mode = effective_mode
        meta.auto_detected_mode = auto_mode
        meta.model_warnings = model_warnings
        meta.char_count = len(final)
        meta.config = gen_config.to_debug_dict()
        meta.provider_output_field = "num_predict" if chat_provider.name in {"exile-ai", "ollama"} else "max_tokens"
        if meta.latency_ms is None:
            meta.latency_ms = (time.perf_counter() - started) * 1000
        meta.two_pass_used = do_plan
        if web_meta.get("used"):
            valid_ids = {s.get("id") for s in web_meta.get("sources", []) if s.get("id")}
            web_meta["citations_used"] = citations_used_in_answer(final, valid_ids)
            meta.config = {**(meta.config or {}), "web_search": web_meta}

        pipeline_stages = ["draft"]
        if do_plan:
            pipeline_stages.insert(0, "plan")
        critique_data: dict[str, Any] = {}
        revised = False

        # Quality gate -> bounded critique + revision (emitting subtle statuses).
        if delib.enable_quality_gate:
            gate = evaluate_quality(
                final,
                response_depth=response_depth,
                response_mode=effective_mode,
                pipeline_mode=pipeline_mode,
                user_message=user_message,
                finish_reason=meta.finish_reason,
                web_used=bool(web_meta.get("used")),
                has_citations=bool(web_meta.get("citations_used")),
            )
            pipeline_stages.append("quality_gate")
            passes = 0
            while (
                delib.enable_revision_pass
                and not gate.passed
                and passes < delib.max_reasoning_passes
            ):
                problems = list(gate.problems)
                improvements = list(gate.required_improvements)
                if delib.enable_self_critique:
                    yield {"type": "status", "phase": "checking", "message": "Checking answer…"}
                    critique_data = await critique_draft(
                        chat_provider, user_message=user_message, draft=final, model=model_name
                    )
                    pipeline_stages.append("critique")
                    problems = (critique_data.get("problems") or []) + problems
                    improvements = (critique_data.get("required_improvements") or []) + improvements

                yield {"type": "status", "phase": "improving", "message": "Improving answer…"}
                revised_text, revised_meta = await revise_draft(
                    chat_provider, user_message=user_message, draft=final,
                    problems=problems, improvements=improvements, model=model_name,
                    response_depth=response_depth, temperature=temperature,
                )
                pipeline_stages.append("revision")
                passes += 1
                new_gate = evaluate_quality(
                    revised_text,
                    response_depth=response_depth,
                    response_mode=effective_mode,
                    pipeline_mode=pipeline_mode,
                    user_message=user_message,
                    finish_reason=revised_meta.finish_reason,
                    web_used=bool(web_meta.get("used")),
                    has_citations=bool(web_meta.get("citations_used")),
                )
                if revised_text and new_gate.score >= gate.score:
                    final = revised_text
                    meta = revised_meta
                    meta.response_depth = response_depth
                    meta.response_mode = effective_mode
                    meta.auto_detected_mode = auto_mode
                    meta.model_warnings = model_warnings
                    meta.two_pass_used = do_plan
                    meta.char_count = len(final)
                    gate = new_gate
                    revised = True
                    meta.short_answer_retry = True
                    yield {"type": "replace", "content": final}
                if gate.passed:
                    break
            meta.config = {**(meta.config or {}), "quality": gate.to_dict()}

        meta.config = {
            **(meta.config or {}),
            "pipeline": {
                "pipeline_mode": pipeline_mode,
                "settings": delib.to_dict(),
                "stages": pipeline_stages,
                "critique": critique_data,
                "revised": revised,
            },
        }

        # Retrieval honesty gate: flag pretend-access / stale-as-current / mock cites.
        if retrieval_result is not None:
            from app.retrieval.quality_gate import check_retrieval_quality

            rgate = check_retrieval_quality(
                answer=final,
                decision=retrieval_result.decision,
                evidence=retrieval_result.evidence,
                mock_active=retrieval_result.mock_active,
                search_unavailable=retrieval_result.search_unavailable,
                valid_source_count=len(retrieval_result.valid_sources),
            )
            meta.config = {
                **(meta.config or {}),
                "retrieval": {**retrieval_result.to_meta(), "gate": rgate.to_dict()},
            }
            if not rgate.passed:
                final = (
                    final
                    + "\n\n---\n**Retrieval check:** "
                    + " ".join(rgate.problems)
                    + " Treat any unverified claims above as inference, not confirmed facts."
                )
                meta.char_count = len(final)
                yield {"type": "replace", "content": final}
                yield {
                    "type": "retrieval",
                    "phase": "gate",
                    "message": "Retrieval quality issues detected",
                    "problems": rgate.problems,
                }

        reasoning_summary = (
            "I planned the answer privately and quality-checked it."
            if do_plan else "I used recent conversation context."
        )
        self.conversations.add_message(
            conversation_id,
            "assistant",
            final,
            reasoning_summary=reasoning_summary,
            meta={"citations": retrieved, "generation": meta.to_dict(), "web_search": web_meta},
        )
        self._last_generation = meta.to_dict()

    def _stream_pipeline_mode(self, effort: ReasoningEffort, response_depth: str, response_mode: str) -> str:
        if effort == ReasoningEffort.FAST or response_depth == "concise":
            return "fast"
        if response_depth == "balanced":
            return "normal"
        if response_depth == "deep_dive" or effort == ReasoningEffort.MAX:
            return "deep_reasoning"
        if response_mode in {"coding", "troubleshooting", "recipe", "tutor", "research"}:
            return response_mode
        return "detailed"
