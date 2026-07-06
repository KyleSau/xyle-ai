"""Decide whether a chat message is a request to produce C++ code."""

from __future__ import annotations

import re

# Explicit C++ language signals.
# NOTE: \b does not work directly after "++" (both are non-word chars), so C++/g++
# use a letter lookbehind instead of a trailing word boundary.
_CPP_SIGNAL = re.compile(
    r"((?<![a-z])c\+\+|\bcpp\b|c\s*plus\s*plus|\.cpp\b|\.hpp\b|\.cxx\b|(?<![a-z])g\+\+"
    r"|\bmsvc\b|\bcl\.exe\b|#include\s*<|std::|\bstd\s+lib\b|\biostream\b|\bcout\b|\bcmake\b)",
    re.I,
)

# Action verbs that mean "produce/change code" (not just discuss).
_CODE_VERB = re.compile(
    r"\b(write|create|make|generate|implement|build|compile|code|program|"
    r"fix|debug|refactor|add|rewrite|convert|port|optimi[sz]e|solve)\b",
    re.I,
)

_CPP_FENCE = re.compile(r"```[ \t]*(cpp|c\+\+|cxx|cc)\b", re.I)
# Explicit non-C++ language request — never route to the C++ compile-verify loop.
_NON_CPP_LANG = re.compile(
    r"\b(python|javascript|typescript|java|rust|golang|\bgo\b|ruby|php|swift|kotlin|"
    r"csharp|c#|sql|html|css|bash|powershell|lua|scala|dart|zig)\b",
    re.I,
)


def is_cpp_request(message: str) -> bool:
    if not message or not message.strip():
        return False
    if _NON_CPP_LANG.search(message):
        return False
    # A pasted C++ code fence is a strong signal on its own (e.g. "fix this").
    if _CPP_FENCE.search(message):
        return True
    if not _CPP_SIGNAL.search(message):
        return False
    # Require an action verb so "what is c++?" / "explain c++ templates" don't compile.
    return bool(_CODE_VERB.search(message))
