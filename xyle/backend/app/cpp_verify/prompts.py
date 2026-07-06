"""System and repair prompts for the C++ compile-verify loop."""

from __future__ import annotations


def cpp_system_prompt(std: str, compilers: list[str]) -> str:
    targets = []
    if "gpp" in compilers:
        targets.append("g++ (GCC)")
    if "msvc" in compilers:
        targets.append("MSVC cl.exe")
    target_str = " and ".join(targets) if targets else "a standard C++ compiler"
    return (
        "You are a senior C++ engineer. You write C++ that COMPILES on the first try.\n"
        f"Target: {target_str} on Windows, standard {std}.\n\n"
        "Hard requirements for every answer:\n"
        "1. Output ONE complete, self-contained program in a single ```cpp code block.\n"
        "2. Include every header you use (e.g. <iostream>, <vector>, <string>, <algorithm>, "
        "<cstdint>, <memory>). Do not rely on transitive includes.\n"
        "3. Define a working `int main()`. The program must build and link into an executable.\n"
        "4. Use only real, standard C++ APIs. Never invent functions, headers, or library calls. "
        "If unsure an API exists, use a standard alternative you are certain of.\n"
        "5. Write portable ISO C++ — no compiler-specific extensions unless explicitly asked. "
        "Avoid non-standard headers like <bits/stdc++.h> and MSVC-only pragmas.\n"
        "6. Match declarations and definitions; fully qualify names (std::) or add the right using-declarations.\n"
        "7. No placeholders, TODOs, or omitted bodies — the code must be complete.\n\n"
        "Keep the prose brief. The code block is what matters and it MUST compile."
    )


def format_retry_prompt() -> str:
    return (
        "Your previous answer did not include a compilable C++ program in a ```cpp fenced code block. "
        "Return the COMPLETE solution again: a short note if needed, then ONE ```cpp block with a "
        "self-contained program (all #includes and a working int main()). Do not omit the fence or the code."
    )


def fallback_coding_system_prompt() -> str:
    return (
        "You are a helpful coding assistant. Write clear, complete code for the user's request. "
        "Use fenced code blocks with the correct language tag (```python, ```javascript, ```cpp, etc.). "
        "Prefer the language the user asked for; if unspecified, Python is a sensible default."
    )


def repair_prompt(source: str, failures: list[tuple[str, str, list[str]]], std: str) -> str:
    """failures: list of (compiler_name, full_output, parsed_errors)."""
    blocks = []
    for name, output, errors in failures:
        err_lines = "\n".join(errors[:15]) if errors else output[:1500]
        blocks.append(f"### {name} reported:\n{err_lines}")
    joined = "\n\n".join(blocks)
    return (
        "The C++ program you just wrote FAILED to compile. Here is the exact compiler output.\n\n"
        f"{joined}\n\n"
        "Fix the ACTUAL cause of each error. Common causes: missing #include, wrong or invented "
        "API, type mismatch, missing template argument, undeclared identifier, or a link error "
        "(undefined reference) from a declared-but-undefined function.\n"
        f"Return the COMPLETE corrected program in a single ```cpp block, standard {std}, "
        "self-contained with all headers and a working main(). Do not repeat the same mistake. "
        "Do not truncate. A one-line note on what you changed is fine, but the full code is required."
    )
