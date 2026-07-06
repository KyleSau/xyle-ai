from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class RiskLevel(str, Enum):
    SAFE = "safe"
    READ = "read"
    NETWORK = "network"
    WRITE = "write"
    EXECUTE = "execute"
    DESTRUCTIVE = "destructive"
    EXTERNAL_ACTION = "external_action"


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    risk_level: RiskLevel
    approval_required: bool = False
    explicit_confirmation_required: bool = False
    handler: Callable[[dict[str, Any], dict[str, Any]], Any] | None = None
    audit_log: bool = True


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list_tools(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def execute(self, name: str, args: dict[str, Any], ctx: dict[str, Any] | None = None) -> Any:
        spec = self.get(name)
        if not spec or not spec.handler:
            raise KeyError(f"Tool not found or not implemented: {name}")
        return spec.handler(args, ctx or {})


def build_registry(rag_search=None, uploads_dir=None) -> ToolRegistry:
    from pathlib import Path

    from app.config import settings

    registry = ToolRegistry()
    uploads = Path(uploads_dir or settings.uploads_dir)

    def list_files(args, ctx):
        files = []
        for p in uploads.glob("**/*"):
            if p.is_file():
                files.append({"path": str(p.relative_to(uploads)), "size": p.stat().st_size})
        return {"files": files}

    def read_file(args, ctx):
        path = uploads / args["path"]
        if not path.exists() or not path.is_file():
            return {"error": "File not found"}
        text = path.read_text(encoding="utf-8", errors="replace")
        return {"path": args["path"], "content": text[:10000]}

    def parse_pdf(args, ctx):
        import fitz

        path = uploads / args["path"]
        pages = []
        with fitz.open(path) as doc:
            for i, page in enumerate(doc, start=1):
                pages.append({"page": i, "text": page.get_text("text")[:5000]})
        return {"pages": pages}

    def parse_txt(args, ctx):
        path = uploads / args["path"]
        return {"content": path.read_text(encoding="utf-8", errors="replace")[:20000]}

    def parse_markdown(args, ctx):
        return parse_txt(args, ctx)

    def vector_search(args, ctx):
        if not rag_search:
            return {"chunks": [], "note": "RAG not configured"}
        return rag_search(args.get("query", ""), args.get("top_k", 5))

    def web_search_stub(args, ctx):
        return {"status": "stub", "query": args.get("query"), "results": []}

    def fetch_webpage_stub(args, ctx):
        return {"status": "stub", "url": args.get("url"), "content": ""}

    def run_python(args, ctx):
        from app.tools.sandbox import run_python_sandbox

        code = args.get("code", "")
        timeout = ctx.get("sandbox_timeout", 10)
        return run_python_sandbox(code, timeout=timeout)

    def run_tests(args, ctx):
        return {"status": "stub", "note": "Use run_python sandbox for MVP test snippets"}

    specs = [
        ToolSpec("list_files", "List uploaded files", {"path": "object"}, {"files": "array"}, RiskLevel.READ, handler=list_files),
        ToolSpec("read_file", "Read a text file", {"path": "string"}, {"content": "string"}, RiskLevel.READ, handler=read_file),
        ToolSpec("parse_pdf", "Parse PDF pages", {"path": "string"}, {"pages": "array"}, RiskLevel.READ, handler=parse_pdf),
        ToolSpec("parse_txt", "Parse TXT file", {"path": "string"}, {"content": "string"}, RiskLevel.READ, handler=parse_txt),
        ToolSpec("parse_markdown", "Parse Markdown file", {"path": "string"}, {"content": "string"}, RiskLevel.READ, handler=parse_markdown),
        ToolSpec("vector_search", "Search indexed documents", {"query": "string", "top_k": "integer"}, {"chunks": "array"}, RiskLevel.READ, handler=vector_search),
        ToolSpec("web_search", "Search the web (stub)", {"query": "string"}, {"results": "array"}, RiskLevel.NETWORK, approval_required=True, handler=web_search_stub),
        ToolSpec("fetch_webpage", "Fetch webpage (stub)", {"url": "string"}, {"content": "string"}, RiskLevel.NETWORK, approval_required=True, handler=fetch_webpage_stub),
        ToolSpec("run_python", "Run Python in isolated subprocess", {"code": "string"}, {"output": "string"}, RiskLevel.EXECUTE, approval_required=True, handler=run_python),
        ToolSpec("run_tests", "Run tests (stub)", {"path": "string"}, {"results": "object"}, RiskLevel.EXECUTE, approval_required=True, handler=run_tests),
    ]
    for spec in specs:
        registry.register(spec)
    return registry
