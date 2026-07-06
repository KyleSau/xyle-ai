"""Generate C++ from a chat request, compile it for real, and repair until it builds.

Yields SSE-style event dicts compatible with the existing chat stream:
- ``status`` events for progress (ephemeral, not part of the answer)
- ``cpp_build`` events with structured build results (no ``content`` field, so the
  frontend never folds them into the answer text)
- ``token`` events carrying the final, build-verified answer
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, AsyncIterator

from app import config
from app.conversation.manager import ConversationManager
from app.generation.config import build_generation_config
from app.generation.metadata import GenerationMetadata
from app.providers.base import ModelProvider
from app.cpp_verify import compiler as cc
from app.cpp_verify.extract import extract_cpp, has_non_cpp_code_fence
from app.cpp_verify.prompts import (
    cpp_system_prompt,
    fallback_coding_system_prompt,
    format_retry_prompt,
    repair_prompt,
)


class CppVerifyService:
    def __init__(self, provider: ModelProvider, conversations: ConversationManager, *, model: str | None = None):
        self.provider = provider
        self.conversations = conversations
        self.model = model
        self.generation: dict[str, Any] = {}

    async def stream(
        self,
        *,
        conversation_id: str,
        user_message: str,
        temperature: float | None = None,
        response_depth: str = "detailed",
        enable_thinking: bool = False,
    ) -> AsyncIterator[dict[str, Any]]:
        started = time.perf_counter()
        compilers = cc.select_compilers(config.settings.cpp_prefer_compiler)
        self.conversations.add_message(conversation_id, "user", user_message)

        if not compilers:
            async for ev in self._passthrough_no_compiler(
                conversation_id, user_message, temperature, response_depth, enable_thinking
            ):
                yield ev
            return

        gen_config = build_generation_config(
            response_depth=response_depth, temperature=temperature,
            stream=False, enable_thinking=enable_thinking,
        )
        history = self.conversations.get_messages(conversation_id)
        base_messages = self._build_messages(history, user_message, compilers)

        max_compile_attempts = max(1, config.settings.cpp_max_fix_attempts + 1)
        max_format_retries = 2
        last_answer = ""
        last_meta = GenerationMetadata()
        last_results: list[cc.CompileResult] = []
        attempts_used = 0

        # Phase 1 — get a ```cpp block (retry if the model returns prose only).
        messages = base_messages
        yield _status("cpp_generate", "Writing C++…")
        for format_try in range(max_format_retries + 1):
            if format_try > 0:
                yield _status("cpp_format", "Re-requesting C++ code block…")
                messages = base_messages + [
                    {"role": "assistant", "content": last_answer or "(empty response)"},
                    {"role": "user", "content": format_retry_prompt()},
                ]
            answer, meta = await self.provider.complete(
                messages, model=self.model, gen_config=gen_config
            )
            last_answer, last_meta = answer, meta
            if extract_cpp(answer) or has_non_cpp_code_fence(answer):
                break

        if not extract_cpp(last_answer):
            async for ev in self._deliver_coding_fallback(
                conversation_id=conversation_id,
                user_message=user_message,
                history=history,
                last_answer=last_answer,
                last_meta=last_meta,
                temperature=temperature,
                response_depth=response_depth,
                enable_thinking=enable_thinking,
                started=started,
            ):
                yield ev
            return

        # Phase 2 — compile and repair using real compiler errors.
        for compile_try in range(max_compile_attempts):
            attempts_used = compile_try + 1
            if compile_try > 0:
                failures = [
                    (r.compiler, r.output, r.errors) for r in last_results if not r.ok
                ]
                yield _status(
                    "cpp_fix",
                    f"Build failed — fixing (attempt {compile_try + 1}/{max_compile_attempts})…",
                )
                messages = base_messages + [
                    {"role": "assistant", "content": last_answer},
                    {"role": "user", "content": repair_prompt(
                        extract_cpp(last_answer) or last_answer, failures, config.settings.cpp_std
                    )},
                ]
                answer, meta = await self.provider.complete(
                    messages, model=self.model, gen_config=gen_config
                )
                last_answer, last_meta = answer, meta
                if not extract_cpp(last_answer):
                    async for ev in self._deliver_coding_fallback(
                        conversation_id=conversation_id,
                        user_message=user_message,
                        history=history,
                        last_answer=last_answer,
                        last_meta=last_meta,
                        temperature=temperature,
                        response_depth=response_depth,
                        enable_thinking=enable_thinking,
                        started=started,
                    ):
                        yield ev
                    return

            names = ", ".join("g++" if c == "gpp" else "MSVC" for c in compilers)
            yield _status("cpp_compile", f"Compiling with {names}…")
            source = extract_cpp(last_answer)
            assert source is not None
            last_results = await self._compile_all(compilers, source)

            if all(r.ok for r in last_results):
                break

        ok = bool(last_results) and all(r.ok for r in last_results)
        badge = _build_badge(ok, last_results, attempts_used, has_code=bool(extract_cpp(last_answer)))
        final = f"{badge}\n\n{last_answer}".strip()

        yield {
            "type": "cpp_build",
            "ok": ok,
            "attempts": attempts_used,
            "compilers": [r.to_dict() for r in last_results],
        }
        yield {"type": "token", "content": final}

        meta = last_meta
        meta.response_depth = response_depth
        meta.response_mode = "coding"
        meta.char_count = len(final)
        if meta.latency_ms is None:
            meta.latency_ms = (time.perf_counter() - started) * 1000
        meta.config = {
            **(meta.config or {}),
            "cpp_verify": {
                "ok": ok,
                "attempts": attempts_used,
                "std": config.settings.cpp_std,
                "compilers": [r.to_dict() for r in last_results],
            },
        }
        self.generation = meta.to_dict()
        self.conversations.add_message(
            conversation_id,
            "assistant",
            final,
            reasoning_summary=(
                f"I wrote the C++ and verified it compiles with {len(last_results)} compiler(s)."
                if ok else "I wrote the C++ but it did not fully compile after repair attempts."
            ),
            meta={"generation": self.generation},
        )

    async def _deliver_coding_fallback(
        self,
        *,
        conversation_id: str,
        user_message: str,
        history,
        last_answer: str,
        last_meta: GenerationMetadata,
        temperature: float | None,
        response_depth: str,
        enable_thinking: bool,
        started: float,
    ) -> AsyncIterator[dict[str, Any]]:
        """Answer normally when compile-verify cannot extract/build C++."""
        if last_answer.strip() and has_non_cpp_code_fence(last_answer):
            final = last_answer.strip()
            meta = last_meta
            reasoning = "I answered with code in another language; C++ compile verification was skipped."
        elif last_answer.strip() and len(last_answer.strip()) > 120:
            final = last_answer.strip()
            meta = last_meta
            reasoning = "I answered without C++ compile verification because no compilable C++ block was returned."
        else:
            yield _status("cpp_fallback", "Answering without compile verification…")
            gen_config = build_generation_config(
                response_depth=response_depth, temperature=temperature,
                stream=False, enable_thinking=enable_thinking,
            )
            messages: list[dict[str, str]] = [
                {"role": "system", "content": fallback_coding_system_prompt()},
            ]
            recent = [m for m in history if m.role in {"user", "assistant"}][-6:]
            for m in recent:
                if m.role == "user" and m.content == user_message:
                    continue
                messages.append({"role": m.role, "content": m.content})
            messages.append({"role": "user", "content": user_message})
            final, meta = await self.provider.complete(
                messages, model=self.model, gen_config=gen_config
            )
            final = final.strip()
            reasoning = "I answered with code after C++ compile verification could not produce a buildable program."

        yield {
            "type": "cpp_build",
            "ok": False,
            "attempts": 0,
            "compilers": [],
            "skipped": True,
        }
        yield {"type": "token", "content": final}

        meta.response_depth = response_depth
        meta.response_mode = "coding"
        meta.char_count = len(final)
        if meta.latency_ms is None:
            meta.latency_ms = (time.perf_counter() - started) * 1000
        meta.config = {
            **(meta.config or {}),
            "cpp_verify": {"ok": False, "attempts": 0, "skipped": True, "compilers": []},
        }
        self.generation = meta.to_dict()
        self.conversations.add_message(
            conversation_id,
            "assistant",
            final,
            reasoning_summary=reasoning,
            meta={"generation": self.generation},
        )

    def _build_messages(self, history, user_message: str, compilers: list[str]) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = [
            {"role": "system", "content": cpp_system_prompt(config.settings.cpp_std, compilers)}
        ]
        # Recent turns for context (exclude the just-added user message).
        recent = [m for m in history if m.role in {"user", "assistant"}][-6:]
        for m in recent:
            if m.role == "user" and m.content == user_message:
                continue
            messages.append({"role": m.role, "content": m.content})
        messages.append({"role": "user", "content": user_message})
        return messages

    async def _compile_all(self, compilers: list[str], source: str) -> list[cc.CompileResult]:
        results: list[cc.CompileResult] = []
        for kind in compilers:
            res = await asyncio.to_thread(
                cc.compile_one, kind, source, std=config.settings.cpp_std, timeout=config.settings.cpp_compile_timeout
            )
            if res is not None:
                results.append(res)
        return results

    async def _passthrough_no_compiler(
        self, conversation_id, user_message, temperature, response_depth, enable_thinking
    ) -> AsyncIterator[dict[str, Any]]:
        """No compiler installed: still answer with strong C++ guidance, no verification."""
        yield _status("cpp_generate", "Writing C++ (no compiler found to verify)…")
        gen_config = build_generation_config(
            response_depth=response_depth, temperature=temperature,
            stream=False, enable_thinking=enable_thinking,
        )
        history = self.conversations.get_messages(conversation_id)
        messages = self._build_messages(history, user_message, [])
        answer, meta = await self.provider.complete(messages, model=self.model, gen_config=gen_config)
        note = (
            "> ℹ️ No C++ compiler (g++ or MSVC) was found on the server, so this code "
            "could not be auto-compiled. Install one to enable build verification."
        )
        final = f"{note}\n\n{answer}".strip()
        yield {"type": "token", "content": final}
        meta.response_mode = "coding"
        meta.char_count = len(final)
        self.generation = meta.to_dict()
        self.conversations.add_message(
            conversation_id, "assistant", final,
            reasoning_summary="I wrote C++ but no compiler was available to verify it.",
            meta={"generation": self.generation},
        )


def _status(phase: str, message: str) -> dict[str, Any]:
    return {"type": "status", "phase": phase, "message": message}


def _compiler_label(r: cc.CompileResult) -> str:
    """Prefer a self-descriptive version (e.g. 'GCC 15.2.0') over 'g++ GCC 15.2.0'."""
    version = (r.version or "").strip()
    if version and version.split()[0].upper() in {"GCC", "CLANG", "MSVC"}:
        return version
    return f"{r.compiler} {version}".strip()


def _build_badge(ok: bool, results: list[cc.CompileResult], attempts: int, *, has_code: bool) -> str:
    if not has_code:
        return "> ℹ️ No C++ code block was produced, so nothing was compiled."
    if not results:
        return "> ⚠️ Could not compile (no compiler available)."
    if ok:
        parts = [_compiler_label(r) for r in results]
        tries = "" if attempts <= 1 else f" after {attempts} attempts"
        return f"> ✅ **Build verified** — compiled with {', '.join(parts)} (std {config.settings.cpp_std}){tries}."
    # Failed: summarize remaining errors.
    lines = ["> ⚠️ **Build failed** after " f"{attempts} attempt(s). Remaining compiler errors:", ">"]
    for r in results:
        if r.ok:
            continue
        lines.append(f"> **{r.compiler}:**")
        for e in r.errors[:6]:
            lines.append(f"> - `{e}`")
        if not r.errors and r.output:
            lines.append(f"> - `{r.output[:200]}`")
    return "\n".join(lines)
