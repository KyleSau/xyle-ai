"""Multi-turn chat session with conversation history."""

from __future__ import annotations

from dataclasses import dataclass, field

from exile_ai.prompts import build_system_prompt


@dataclass
class ChatSession:
    """Maintains conversation history across turns."""

    model: object
    system_message: str
    history: list[dict[str, str]] = field(default_factory=list)
    max_turns: int = 50

    @classmethod
    def from_model(cls, model, name: str = "ExileAi", max_turns: int = 50) -> ChatSession:
        return cls(
            model=model,
            system_message=build_system_prompt(name=name),
            max_turns=max_turns,
        )

    def _trim_history(self) -> None:
        if self.max_turns <= 0:
            return
        max_messages = self.max_turns * 2
        keep = max(max_messages - 2, 0)
        if len(self.history) > keep:
            self.history = self.history[-keep:]

    def send(self, user_message: str, max_new_tokens: int | None = None) -> str:
        self._trim_history()
        response = self.model.chat(
            user_message,
            system_message=self.system_message,
            history=list(self.history),
            max_new_tokens=max_new_tokens,
        )
        self.history.append({"role": "user", "content": user_message})
        self.history.append({"role": "assistant", "content": response})
        return response

    def clear(self) -> None:
        self.history.clear()
