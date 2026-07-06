from __future__ import annotations

from pathlib import Path

from app.config import settings
from app.tools.registry import RiskLevel, ToolRegistry, ToolSpec
from app.code_agent import commands as cmd
from app.code_agent import workspace as ws


def register_code_tools(registry: ToolRegistry, workspace_root: Path | None = None) -> None:
    root = workspace_root or settings.workspace_root_path

    def search_project_files(args, ctx):
        return {"matches": ws.search_files(root, args.get("query", ""), args.get("limit", 20))}

    def apply_project_patch(args, ctx):
        return ws.apply_patch(root, args["path"], args.get("old", ""), args.get("new", ""))

    def run_project_command(args, ctx):
        result = cmd.run_command(args["command"], str(root), ctx.get("timeout", settings.code_agent_command_timeout))
        return {
            "command": result.command,
            "allowed": result.allowed,
            "passed": result.passed,
            "exit_code": result.exit_code,
            "stdout": result.stdout[:8000],
            "stderr": result.stderr[:8000],
            "blocked_reason": result.blocked_reason,
        }

    def run_project_tests(args, ctx):
        command = args.get("command") or "pytest"
        return run_project_command({"command": command}, ctx)

    def project_git_diff(args, ctx):
        return ws.get_git_diff(root)

    specs = [
        ToolSpec(
            "search_files",
            "Search project files by text",
            {"query": "string", "limit": "integer"},
            {"matches": "array"},
            RiskLevel.READ,
            handler=search_project_files,
        ),
        ToolSpec(
            "apply_patch",
            "Apply a minimal text patch to a project file",
            {"path": "string", "old": "string", "new": "string"},
            {"updated": "boolean"},
            RiskLevel.WRITE,
            approval_required=True,
            handler=apply_project_patch,
        ),
        ToolSpec(
            "run_command",
            "Run an allowlisted build/test command",
            {"command": "string"},
            {"exit_code": "integer"},
            RiskLevel.EXECUTE,
            approval_required=True,
            handler=run_project_command,
        ),
        ToolSpec(
            "run_tests",
            "Run allowlisted test command",
            {"command": "string"},
            {"exit_code": "integer"},
            RiskLevel.EXECUTE,
            approval_required=True,
            handler=run_project_tests,
        ),
        ToolSpec(
            "get_git_diff",
            "Show git diff for workspace changes",
            {},
            {"diff": "string"},
            RiskLevel.READ,
            handler=project_git_diff,
        ),
    ]
    for spec in specs:
        registry.register(spec)
