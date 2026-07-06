from __future__ import annotations

import re
from typing import Protocol

from app.codebase.schema import CodeSymbol


class SymbolExtractor(Protocol):
    def extract(self, text: str, file_path: str, language: str) -> list[CodeSymbol]: ...


PYTHON_PATTERNS = [
    (r"^class\s+(\w+)\s*[:\(]", "class"),
    (r"^def\s+(\w+)\s*\(", "function"),
    (r"^async\s+def\s+(\w+)\s*\(", "function"),
]

TS_PATTERNS = [
    (r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)", "function"),
    (r"^(?:export\s+)?class\s+(\w+)", "class"),
    (r"^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(", "function"),
    (r"^(?:export\s+)?interface\s+(\w+)", "interface"),
    (r"^(?:export\s+)?type\s+(\w+)", "type"),
]

ROUTE_PATTERNS = [
    (r"@app\.(get|post|put|delete|patch)\([\"']([^\"']+)", "route"),
    (r"@router\.(get|post|put|delete|patch)\([\"']([^\"']+)", "route"),
]


class HeuristicSymbolExtractor:
    """Regex/heuristic symbol extraction — Tree-sitter can replace this later."""

    def extract(self, text: str, file_path: str, language: str) -> list[CodeSymbol]:
        symbols: list[CodeSymbol] = []
        lines = text.splitlines()
        patterns = PYTHON_PATTERNS if language == "python" else TS_PATTERNS if language in {"typescript", "javascript"} else []

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            for pattern, kind in patterns:
                match = re.match(pattern, stripped)
                if not match:
                    continue
                name = match.group(1)
                end = idx
                while end < len(lines) and end - idx < 120:
                    if end > idx and language == "python" and lines[end].strip() and not lines[end].startswith((" ", "\t")):
                        if not lines[end].strip().startswith("#"):
                            break
                    end += 1
                symbols.append(
                    CodeSymbol(
                        name=name,
                        kind=kind,
                        file_path=file_path,
                        start_line=idx,
                        end_line=min(end, len(lines)),
                        signature=stripped[:160],
                    )
                )
                break

            for pattern, kind in ROUTE_PATTERNS:
                match = re.search(pattern, stripped)
                if match:
                    route_path = match.group(2) if match.lastindex and match.lastindex >= 2 else match.group(1)
                    symbols.append(
                        CodeSymbol(
                            name=route_path,
                            kind=kind,
                            file_path=file_path,
                            start_line=idx,
                            end_line=idx,
                            signature=stripped[:160],
                        )
                    )
        return symbols


def extract_imports(text: str, language: str) -> list[str]:
    imports: list[str] = []
    if language == "python":
        for line in text.splitlines():
            m = re.match(r"^(?:from\s+(\S+)\s+import|import\s+(\S+))", line.strip())
            if m:
                imports.append(m.group(1) or m.group(2))
    elif language in {"typescript", "javascript"}:
        for line in text.splitlines():
            m = re.match(r"""^import\s+.*?\s+from\s+['"]([^'"]+)['"]""", line.strip())
            if m:
                imports.append(m.group(1))
    return imports[:50]
