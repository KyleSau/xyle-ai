from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.reasoning_effort import ReasoningEffort


class LegacyChatMessage(BaseModel):
    role: str
    content: str = ""


class ChatRequest(BaseModel):
    """Accepts native backend payload and legacy frontend `{ sessionId, messages }` shape."""

    model_config = ConfigDict(extra="ignore")

    conversation_id: str | None = None
    message: str | None = None
    model: str | None = None
    provider: str | None = None
    reasoning_effort: ReasoningEffort = ReasoningEffort.NORMAL
    tool_mode: str = "ask_before_tools"
    stream: bool = True
    auto_approve_tools: bool = False

    sessionId: str | None = None
    messages: list[LegacyChatMessage] | None = None
    reasoningEffort: str | None = None
    toolsEnabled: bool | None = None
    ragEnabled: bool | None = None
    temperature: float | None = None
    response_depth: str = "auto"
    response_mode: str = "general"
    response_modifier: str | None = None
    enable_two_pass: bool | None = None
    dev_mode: bool = False
    web_search_mode: str = "auto"
    webSearchMode: str | None = None

    @model_validator(mode="after")
    def normalize_payload(self) -> ChatRequest:
        if not self.message and self.messages:
            for item in reversed(self.messages):
                if item.role == "user" and item.content.strip():
                    self.message = item.content.strip()
                    break

        if not self.message:
            raise ValueError("message is required")

        if self.reasoningEffort:
            effort_map = {
                "low": ReasoningEffort.FAST,
                "medium": ReasoningEffort.NORMAL,
                "high": ReasoningEffort.DEEP,
            }
            self.reasoning_effort = effort_map.get(self.reasoningEffort.lower(), self.reasoning_effort)

        if self.toolsEnabled is not None:
            self.tool_mode = "ask_before_tools" if self.toolsEnabled else "tools_off"

        if self.webSearchMode:
            self.web_search_mode = self.webSearchMode

        return self
