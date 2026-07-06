from __future__ import annotations

from typing import Any, Protocol

from app.tools.registry import ToolRegistry


class McpToolAdapter(Protocol):
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]

    def invoke(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]: ...


class RegistryMcpTool:
    """MCP-compatible wrapper over ToolRegistry handlers."""

    def __init__(self, registry: ToolRegistry, tool_name: str) -> None:
        self.registry = registry
        self.tool_name = tool_name
        spec = registry.get(tool_name)
        if not spec:
            raise KeyError(tool_name)
        self.name = spec.name
        self.description = spec.description
        self.input_schema = spec.input_schema
        self.output_schema = spec.output_schema
        self.risk_level = spec.risk_level.value
        self.approval_required = spec.approval_required

    def invoke(self, args: dict[str, Any], ctx: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            result = self.registry.execute(self.tool_name, args, ctx or {})
            if isinstance(result, dict) and result.get("error"):
                return {"ok": False, "error": result["error"], "data": result}
            return {"ok": True, "data": result}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "data": {}}

    def to_mcp_descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "outputSchema": self.output_schema,
            "risk_level": self.risk_level,
            "approval_required": self.approval_required,
        }


def list_mcp_tools(registry: ToolRegistry) -> list[dict[str, Any]]:
    return [RegistryMcpTool(registry, spec.name).to_mcp_descriptor() for spec in registry.list_tools()]
