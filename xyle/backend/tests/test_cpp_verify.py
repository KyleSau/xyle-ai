from __future__ import annotations

from dataclasses import dataclass

import pytest

from app.cpp_verify import compiler as cc
from app.cpp_verify.detector import is_cpp_request
from app.cpp_verify.extract import extract_cpp, has_non_cpp_code_fence
from app.generation.metadata import GenerationMetadata


# --------------------------------------------------------------------------- #
# Detector
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "msg",
    [
        "write me a c++ program that sorts an array",
        "create a cpp function to reverse a string",
        "fix this ```cpp\nint main(){}\n```",
        "implement a linked list in C++",
        "compile a hello world with g++",
    ],
)
def test_detects_cpp_requests(msg):
    assert is_cpp_request(msg) is True


@pytest.mark.parametrize(
    "msg",
    [
        "what is c++?",
        "explain c++ move semantics",
        "write a python function to sort a list",
        "how do i center a div",
        "",
    ],
)
def test_ignores_non_requests(msg):
    assert is_cpp_request(msg) is False


def test_ignores_explicit_non_cpp_language():
    assert is_cpp_request("write a python script that uses std::cout") is False


# --------------------------------------------------------------------------- #
# Extraction
# --------------------------------------------------------------------------- #
def test_extract_prefers_main_block():
    answer = (
        "Here is a helper:\n\n```cpp\nint helper(){ return 1; }\n```\n\n"
        "And the program:\n\n```cpp\n#include <iostream>\nint main(){ std::cout << 1; }\n```\n"
    )
    code = extract_cpp(answer)
    assert code is not None
    assert "int main" in code


def test_extract_raw_code_without_fences():
    answer = "#include <iostream>\nint main(){ std::cout << 1; return 0; }\n"
    assert extract_cpp(answer) is not None


def test_extract_returns_none_for_prose():
    assert extract_cpp("This is just an explanation of pointers.") is None


def test_has_non_cpp_code_fence():
    assert has_non_cpp_code_fence("```python\nprint(1)\n```") is True
    assert has_non_cpp_code_fence("```cpp\nint main(){}\n```") is False


# --------------------------------------------------------------------------- #
# Error parsing
# --------------------------------------------------------------------------- #
def test_parse_gcc_errors():
    out = (
        "main.cpp: In function 'int main()':\n"
        "main.cpp:2:26: error: 'nope' was not declared in this scope\n"
        "main.cpp:3:1: warning: unused variable\n"
    )
    errors = cc.parse_gcc_errors(out)
    assert any("was not declared" in e for e in errors)
    assert all("warning" not in e for e in errors)


def test_parse_msvc_errors():
    out = "main.cpp(2): error C2065: 'nope': undeclared identifier\n"
    errors = cc.parse_msvc_errors(out)
    assert errors and "C2065" in errors[0]


def test_parse_gcc_linker_error():
    out = "/usr/bin/ld: main.o: undefined reference to `foo()'\ncollect2: error: ld returned 1 exit status\n"
    errors = cc.parse_gcc_errors(out)
    assert any("undefined reference" in e for e in errors)


# --------------------------------------------------------------------------- #
# Compiler selection
# --------------------------------------------------------------------------- #
def test_select_compilers(monkeypatch):
    monkeypatch.setattr(cc, "available_compilers", lambda: ["gpp", "msvc"])
    assert cc.select_compilers("both") == ["gpp", "msvc"]
    assert cc.select_compilers("gpp") == ["gpp"]
    assert cc.select_compilers("msvc") == ["msvc"]
    assert cc.select_compilers("auto") == ["gpp"]

    monkeypatch.setattr(cc, "available_compilers", lambda: ["msvc"])
    assert cc.select_compilers("auto") == ["msvc"]
    assert cc.select_compilers("gpp") == []


# --------------------------------------------------------------------------- #
# End-to-end loop with a stubbed model (real compiler)
# --------------------------------------------------------------------------- #
@dataclass
class _Msg:
    role: str
    content: str


class _FakeConversations:
    def __init__(self):
        self.messages: list[_Msg] = []

    def get_messages(self, conversation_id):
        return list(self.messages)

    def add_message(self, conversation_id, role, content, *, reasoning_summary=None, meta=None):
        self.messages.append(_Msg(role, content))
        return self.messages[-1]


class _ScriptedProvider:
    """Returns queued answers in order, one per complete() call."""

    def __init__(self, answers: list[str]):
        self._answers = list(answers)
        self.calls = 0

    async def complete(self, messages, *, model=None, gen_config=None):
        self.calls += 1
        answer = self._answers.pop(0)
        return answer, GenerationMetadata(finish_reason="stop")


async def _drain(agen):
    events = []
    async for ev in agen:
        events.append(ev)
    return events


@pytest.mark.asyncio
@pytest.mark.skipif(not cc.find_gpp() and not cc.msvc_available(), reason="no C++ compiler installed")
async def test_repair_loop_fixes_broken_code(monkeypatch):
    from app.cpp_verify.service import CppVerifyService

    # Force a single, deterministic compiler for the test.
    monkeypatch.setattr(cc, "select_compilers", lambda prefer: (["gpp"] if cc.find_gpp() else ["msvc"]))

    bad = "```cpp\n#include <iostream>\nint main(){ std::cout << nope; }\n```"
    good = "```cpp\n#include <iostream>\nint main(){ std::cout << \"ok\\n\"; return 0; }\n```"
    provider = _ScriptedProvider([bad, good])
    convos = _FakeConversations()

    svc = CppVerifyService(provider, convos)
    events = await _drain(svc.stream(conversation_id="c1", user_message="write a c++ hello world"))

    build_events = [e for e in events if e.get("type") == "cpp_build"]
    assert build_events and build_events[-1]["ok"] is True
    assert build_events[-1]["attempts"] == 2  # failed once, then fixed
    assert provider.calls == 2

    token_events = [e for e in events if e.get("type") == "token"]
    assert token_events and "Build verified" in token_events[-1]["content"]

    # Assistant answer persisted.
    assert any(m.role == "assistant" and "Build verified" in m.content for m in convos.messages)


@pytest.mark.asyncio
@pytest.mark.skipif(not cc.find_gpp() and not cc.msvc_available(), reason="no C++ compiler installed")
async def test_reports_failure_after_exhausting_attempts(monkeypatch):
    from app import config
    from app.cpp_verify.service import CppVerifyService

    monkeypatch.setattr(cc, "select_compilers", lambda prefer: (["gpp"] if cc.find_gpp() else ["msvc"]))
    monkeypatch.setattr(config.settings, "cpp_max_fix_attempts", 1)

    bad = "```cpp\nint main(){ this_is_not_valid }\n```"
    provider = _ScriptedProvider([bad, bad])
    convos = _FakeConversations()

    svc = CppVerifyService(provider, convos)
    events = await _drain(svc.stream(conversation_id="c1", user_message="write broken c++"))

    build_events = [e for e in events if e.get("type") == "cpp_build"]
    assert build_events and build_events[-1]["ok"] is False
    token_events = [e for e in events if e.get("type") == "token"]
    assert "Build failed" in token_events[-1]["content"]


@pytest.mark.asyncio
async def test_falls_back_to_coding_when_no_cpp_block(monkeypatch):
    from app.cpp_verify.service import CppVerifyService

    monkeypatch.setattr(cc, "select_compilers", lambda prefer: ["gpp"])
    answers = [
        "Here is an explanation without any fenced code.",
        "Still no fenced code block.",
        "Still nothing usable.",
        "```python\nprint('hello')\n```",
    ]
    provider = _ScriptedProvider(answers)
    convos = _FakeConversations()

    svc = CppVerifyService(provider, convos)
    events = await _drain(svc.stream(conversation_id="c1", user_message="write a c++ hello world"))

    build_events = [e for e in events if e.get("type") == "cpp_build"]
    assert build_events and build_events[-1].get("skipped") is True
    token_events = [e for e in events if e.get("type") == "token"]
    assert "print('hello')" in token_events[-1]["content"]
    assert "No C++ code block was produced" not in token_events[-1]["content"]
    assert provider.calls == 4


@pytest.mark.asyncio
async def test_keeps_non_cpp_fence_without_misleading_badge(monkeypatch):
    from app.cpp_verify.service import CppVerifyService

    monkeypatch.setattr(cc, "select_compilers", lambda prefer: ["gpp"])
    provider = _ScriptedProvider(["```javascript\nconsole.log('hi');\n```"])
    convos = _FakeConversations()

    svc = CppVerifyService(provider, convos)
    events = await _drain(svc.stream(conversation_id="c1", user_message="write c++ that logs hi"))

    token_events = [e for e in events if e.get("type") == "token"]
    assert "console.log('hi')" in token_events[-1]["content"]
    assert "No C++ code block was produced" not in token_events[-1]["content"]
    assert provider.calls == 1
