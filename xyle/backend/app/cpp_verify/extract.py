"""Pull the C++ program out of an LLM markdown answer."""

from __future__ import annotations

import re

_FENCE_RE = re.compile(
    r"```[ \t]*(?P<lang>[a-zA-Z0-9+.#-]*)[ \t]*\r?\n(?P<body>.*?)```",
    re.DOTALL,
)
_CPP_LANGS = {"cpp", "c++", "cc", "cxx", "c", "cplusplus", ""}
_NON_CPP_LANGS = {
    "python", "py", "javascript", "js", "typescript", "ts", "tsx", "jsx",
    "java", "kotlin", "rust", "rs", "go", "golang", "ruby", "rb", "php",
    "swift", "csharp", "cs", "sql", "html", "css", "bash", "sh", "shell",
    "powershell", "ps1", "lua", "r", "scala", "dart", "zig",
}


def extract_cpp(answer: str) -> str | None:
    """Return the most likely full C++ source from a markdown answer, or None."""
    blocks: list[tuple[str, str]] = [
        (m.group("lang").lower(), m.group("body")) for m in _FENCE_RE.finditer(answer)
    ]
    candidates = [body for lang, body in blocks if lang in _CPP_LANGS and body.strip()]

    if not candidates:
        # No fences — maybe the whole answer is raw code.
        if _looks_like_cpp(answer):
            return answer.strip() + "\n"
        return None

    # Prefer a block that defines main(); otherwise the longest candidate.
    with_main = [b for b in candidates if re.search(r"\bint\s+main\s*\(", b)]
    chosen = max(with_main or candidates, key=len)
    return chosen.strip() + "\n"


def _looks_like_cpp(text: str) -> bool:
    signals = ("#include", "int main", "std::", "using namespace", "template<", "cout")
    hits = sum(1 for s in signals if s in text)
    return hits >= 2


def has_non_cpp_code_fence(answer: str) -> bool:
    """True when the answer contains a fenced block tagged as a non-C++ language."""
    for m in _FENCE_RE.finditer(answer):
        lang = m.group("lang").lower()
        if lang in _NON_CPP_LANGS and m.group("body").strip():
            return True
    return False
