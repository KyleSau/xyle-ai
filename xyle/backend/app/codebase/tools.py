from __future__ import annotations

from typing import Any, Callable

from app.code_agent import commands as cmd
from app.code_agent.workspace import get_git_diff
from app.codebase.indexer import CodebaseIndexer
from app.codebase.retrieval import HybridCodeRetriever
from app.config import settings
from app.tools.registry import RiskLevel, ToolRegistry, ToolSpec


def register_codebase_tools(
    registry: ToolRegistry,
    indexer: CodebaseIndexer | None = None,
    retriever: HybridCodeRetriever | None = None,
    trace_logger=None,
) -> None:
    idx = indexer or CodebaseIndexer()
    hybrid = retriever or HybridCodeRetriever(idx)
    root = idx.root

    def _log(tool: str, args: dict, result: dict, ctx: dict) -> dict:
        if trace_logger and ctx.get("conversation_id"):
            trace_logger.log("codebase_tool", {"tool": tool, "args": args, "result_keys": list(result.keys())}, ctx["conversation_id"])
        return result

    def repo_map(args, ctx):
        return _log("repo_map", args, {"files": idx.repo_map(args.get("limit", 100))}, ctx)

    def search_code(args, ctx):
        query = args.get("query", "")
        return _log("search_code", args, {"results": idx.keyword_search(query, args.get("limit", 20))}, ctx)

    def semantic_code_search(args, ctx):
        query = args.get("query", "")
        return _log("semantic_code_search", args, {"results": idx.semantic_search(query, args.get("limit", 10))}, ctx)

    def symbol_lookup(args, ctx):
        return _log("symbol_lookup", args, {"symbols": idx.symbol_lookup(args.get("name", ""), args.get("limit", 10))}, ctx)

    def read_file(args, ctx):
        return _log("read_file", args, idx.read_file(args["path"]), ctx)

    def read_file_range(args, ctx):
        return _log(
            "read_file_range",
            args,
            idx.read_file_range(args["path"], args.get("start_line", 1), args.get("end_line", 50)),
            ctx,
        )

    def find_related_tests(args, ctx):
        target = args.get("path_or_symbol", "")
        return _log("find_related_tests", args, {"tests": idx.find_related_tests(target, args.get("limit", 5))}, ctx)

    def get_recent_git_diff(args, ctx):
        return _log("get_recent_git_diff", args, get_git_diff(root), ctx)

    def run_typecheck(args, ctx):
        command = args.get("command", "npm run typecheck")
        result = cmd.run_command(command, str(root), settings.code_agent_command_timeout)
        return _log(
            "run_typecheck",
            args,
            {
                "command": result.command,
                "allowed": result.allowed,
                "passed": result.passed,
                "exit_code": result.exit_code,
                "output": result.summary(),
                "error": result.blocked_reason,
            },
            ctx,
        )

    def run_tests(args, ctx):
        command = args.get("command", "pytest")
        result = cmd.run_command(command, str(root), settings.code_agent_command_timeout)
        return _log(
            "run_tests",
            args,
            {
                "command": result.command,
                "allowed": result.allowed,
                "passed": result.passed,
                "exit_code": result.exit_code,
                "output": result.summary(),
                "error": result.blocked_reason,
            },
            ctx,
        )

    def run_build(args, ctx):
        command = args.get("command", "npm run build")
        result = cmd.run_command(command, str(root), settings.code_agent_command_timeout)
        return _log(
            "run_build",
            args,
            {
                "command": result.command,
                "allowed": result.allowed,
                "passed": result.passed,
                "exit_code": result.exit_code,
                "output": result.summary(),
                "error": result.blocked_reason,
            },
            ctx,
        )

    def hybrid_search(args, ctx):
        query = args.get("query", "")
        packed = hybrid.retrieve(query, limit=args.get("limit", 12))
        return _log("hybrid_code_search", args, packed, ctx)

    specs = [
        ("repo_map", "Map indexed repository files", {}, RiskLevel.READ, False, repo_map),
        ("search_code", "Keyword search indexed code", {"query": "string", "limit": "integer"}, RiskLevel.READ, False, search_code),
        ("semantic_code_search", "Semantic code search (stub/keyword overlap)", {"query": "string"}, RiskLevel.READ, False, semantic_code_search),
        ("symbol_lookup", "Lookup symbols by name", {"name": "string"}, RiskLevel.READ, False, symbol_lookup),
        ("read_file", "Read indexed project file", {"path": "string"}, RiskLevel.READ, False, read_file),
        ("read_file_range", "Read file line range", {"path": "string", "start_line": "integer", "end_line": "integer"}, RiskLevel.READ, False, read_file_range),
        ("find_related_tests", "Find likely related test files", {"path_or_symbol": "string"}, RiskLevel.READ, False, find_related_tests),
        ("get_recent_git_diff", "Get recent git diff", {}, RiskLevel.READ, False, get_recent_git_diff),
        ("hybrid_code_search", "Hybrid code retrieval with line numbers", {"query": "string"}, RiskLevel.READ, False, hybrid_search),
        ("run_typecheck", "Run allowlisted typecheck command", {"command": "string"}, RiskLevel.EXECUTE, True, run_typecheck),
        ("run_build", "Run allowlisted build command", {"command": "string"}, RiskLevel.EXECUTE, True, run_build),
    ]
    for name, desc, schema, risk, approval, handler in specs:
        registry.register(
            ToolSpec(name, desc, schema, {"result": "object"}, risk, approval_required=approval, handler=handler)
        )

    if registry.get("run_tests"):
        registry.register(
            ToolSpec(
                "run_tests",
                "Run allowlisted test command",
                {"command": "string"},
                {"result": "object"},
                RiskLevel.EXECUTE,
                approval_required=True,
                handler=run_tests,
            )
        )
