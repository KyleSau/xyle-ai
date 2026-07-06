from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class AgentToolSpec:
    name: str
    description: str
    handler: Callable[[dict[str, Any], dict[str, Any]], Any]
    permission_level: str = "safe_read"


class AgentToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, AgentToolSpec] = {}

    def register(self, spec: AgentToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> AgentToolSpec | None:
        return self._tools.get(name)

    def list_tools(self) -> list[AgentToolSpec]:
        return list(self._tools.values())

    async def execute(self, name: str, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
        spec = self.get(name)
        if not spec:
            raise ValueError(f"Unknown tool: {name}")
        result = spec.handler(args, ctx)
        if hasattr(result, "__await__"):
            return await result
        return result
