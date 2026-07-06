from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from app.conversation.manager import estimate_tokens


@dataclass
class ContextDebugSnapshot:
    trace_id: str
    conversation_id: str | None = None
    provider: str = ""
    model: str = ""
    model_role: str = "chat"
    reasoning_effort: str = ""
    messages: list[dict[str, Any]] = field(default_factory=list)
    token_estimate: int = 0
    retrieved_memories: list[str] = field(default_factory=list)
    retrieved_rag_chunks: list[dict] = field(default_factory=list)
    retrieved_code_chunks: list[dict] = field(default_factory=list)
    tools_available: list[str] = field(default_factory=list)
    tools_called: list[dict] = field(default_factory=list)
    prompt_versions: dict[str, str] = field(default_factory=dict)
    retrieval_reasons: list[str] = field(default_factory=list)
    answer_trace_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "conversation_id": self.conversation_id,
            "provider": self.provider,
            "model": self.model,
            "model_role": self.model_role,
            "reasoning_effort": self.reasoning_effort,
            "messages": [{"role": m.get("role"), "len": len(m.get("content", ""))} for m in self.messages],
            "messages_full": self.messages if len(self.messages) <= 20 else self.messages[:20],
            "token_estimate": self.token_estimate,
            "retrieved_memories": self.retrieved_memories,
            "retrieved_rag_chunks": self.retrieved_rag_chunks,
            "retrieved_code_chunks": self.retrieved_code_chunks,
            "tools_available": self.tools_available,
            "tools_called": self.tools_called,
            "prompt_versions": self.prompt_versions,
            "retrieval_reasons": self.retrieval_reasons,
            "answer_trace_id": self.answer_trace_id,
        }


class ContextDebugger:
    """Inspectable context for every model call."""

    def __init__(self) -> None:
        self._snapshots: dict[str, ContextDebugSnapshot] = {}

    def start(
        self,
        *,
        conversation_id: str | None = None,
        provider: str = "",
        model: str = "",
        model_role: str = "chat",
        reasoning_effort: str = "",
        trace_id: str | None = None,
    ) -> ContextDebugSnapshot:
        tid = trace_id or str(uuid.uuid4())
        snap = ContextDebugSnapshot(
            trace_id=tid,
            conversation_id=conversation_id,
            provider=provider,
            model=model,
            model_role=model_role,
            reasoning_effort=reasoning_effort,
            answer_trace_id=tid,
        )
        self._snapshots[tid] = snap
        return snap

    def record_messages(self, trace_id: str, messages: list[dict[str, str]]) -> None:
        snap = self._snapshots.get(trace_id)
        if not snap:
            return
        snap.messages = messages
        snap.token_estimate = sum(estimate_tokens(m.get("content", "")) for m in messages)

    def record_retrieval(
        self,
        trace_id: str,
        *,
        memories: list[str] | None = None,
        rag_chunks: list[dict] | None = None,
        code_chunks: list[dict] | None = None,
        reasons: list[str] | None = None,
    ) -> None:
        snap = self._snapshots.get(trace_id)
        if not snap:
            return
        if memories:
            snap.retrieved_memories.extend(memories)
        if rag_chunks:
            snap.retrieved_rag_chunks.extend(rag_chunks)
        if code_chunks:
            snap.retrieved_code_chunks.extend(code_chunks)
        if reasons:
            snap.retrieval_reasons.extend(reasons)

    def record_tools(self, trace_id: str, available: list[str] | None = None, called: dict | None = None) -> None:
        snap = self._snapshots.get(trace_id)
        if not snap:
            return
        if available:
            snap.tools_available = available
        if called:
            snap.tools_called.append(called)

    def record_prompt_versions(self, trace_id: str, versions: dict[str, str]) -> None:
        snap = self._snapshots.get(trace_id)
        if snap:
            snap.prompt_versions.update(versions)

    def get(self, trace_id: str) -> ContextDebugSnapshot | None:
        return self._snapshots.get(trace_id)

    def finalize(self, trace_id: str) -> dict[str, Any] | None:
        snap = self._snapshots.get(trace_id)
        return snap.to_dict() if snap else None
