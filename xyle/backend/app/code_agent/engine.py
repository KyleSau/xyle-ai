from __future__ import annotations

import json
import re
from typing import Any

from app.code_agent.schema import CodeAgentResult, CodeAgentState, ValidationResult
from app.code_agent.validator import discover_validation_commands, parse_errors
from app.code_agent.workspace import (
    apply_patch,
    get_git_diff,
    list_files,
    read_file,
    search_files,
)
from app.code_agent.commands import run_command
from app.config import settings
from app.generation.config import XyleGenerationConfig

PATCH_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "patches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old": {"type": "string"},
                    "new": {"type": "string"},
                },
                "required": ["path", "new"],
            },
        }
    },
    "required": ["patches"],
}


class BuildVerifiedCodeAgent:
    """Inspect → patch → validate loop for code generation tasks."""

    def __init__(
        self,
        provider=None,
        workspace_root=None,
        trace_logger=None,
        max_retries: int | None = None,
    ) -> None:
        self.provider = provider
        self.workspace_root = workspace_root or settings.workspace_root_path
        self.trace_logger = trace_logger
        self.max_retries = max_retries if max_retries is not None else settings.code_agent_max_retries

    async def run(
        self,
        goal: str,
        *,
        conversation_id: str | None = None,
        model: str | None = None,
        auto_approve_patches: bool = False,
    ) -> CodeAgentResult:
        result = CodeAgentResult(status="failed", state=CodeAgentState.PLANNING.value)
        root = self.workspace_root

        self._set_state(result, CodeAgentState.INSPECTING)
        config_inspected = self._inspect_project(result, root)
        commands, project_type, config_files = discover_validation_commands(root)
        result.files_inspected.extend(config_files)

        for cfg in config_files:
            payload = read_file(root, cfg)
            if "content" in payload:
                self._log("file_inspected", {"path": cfg}, conversation_id)

        if not commands:
            result.status = "blocked"
            result.state = CodeAgentState.BLOCKED.value
            result.summary = (
                "No validation commands were found in package.json, pyproject.toml, or .NET project files. "
                "Validation unavailable — cannot claim the code builds."
            )
            result.next_steps = ["Add scripts like npm run typecheck, pytest, or dotnet build to the project."]
            self._log("code_agent_blocked", result.to_dict(), conversation_id)
            return result

        result.plan = (
            f"Project type: {project_type}. "
            f"Inspect relevant files, apply a minimal patch, then run: {', '.join(commands)}."
        )
        self._log("code_agent_plan", {"plan": result.plan, "commands": commands}, conversation_id)

        context_files = self._select_context_files(result, root, goal)
        last_errors: list[str] = []

        for attempt in range(self.max_retries + 1):
            if attempt > 0:
                result.retry_count = attempt
                self._set_state(result, CodeAgentState.FIXING)

            self._set_state(result, CodeAgentState.EDITING)
            patches, diagnostic = await self._generate_patches(
                goal,
                context_files,
                root,
                last_errors,
                model=model,
            )
            if not patches:
                msg = diagnostic or "Model did not produce a patch."
                result.remaining_errors.append(msg)
                self._log("code_agent_no_patch", {"reason": msg}, conversation_id)
                continue

            for patch in patches:
                if not auto_approve_patches and patch.get("requires_approval"):
                    result.status = "blocked"
                    result.state = CodeAgentState.BLOCKED.value
                    result.summary = "Patch requires approval before apply_patch can run."
                    return result

                applied = apply_patch(root, patch["path"], patch.get("old", ""), patch.get("new", ""))
                self._log("patch_applied", {"patch": patch, "result": applied}, conversation_id)
                if applied.get("error"):
                    last_errors = [applied["error"]]
                    continue
                if patch["path"] not in result.files_changed:
                    result.files_changed.append(patch["path"])

            self._set_state(result, CodeAgentState.VALIDATING)
            passed_all, validation_results, errors = self._run_validations(result, root, commands)
            result.validation_results = [v.to_dict() for v in validation_results]

            for vr in validation_results:
                self._log(
                    "validation_result",
                    {"command": vr.command, "passed": vr.passed, "summary": vr.output_summary},
                    conversation_id,
                )

            if passed_all:
                diff = get_git_diff(root)
                result.status = "passed"
                result.state = CodeAgentState.PASSED.value
                result.summary = self._build_summary(result, passed=True)
                result.next_steps = ["Review the diff and commit if acceptable."]
                self._log("code_agent_complete", result.to_dict(), conversation_id)
                return result

            last_errors = errors
            result.remaining_errors = errors

        result.status = "failed"
        result.state = CodeAgentState.FAILED.value
        result.summary = self._build_summary(result, passed=False)
        result.next_steps = ["Fix remaining errors manually or provide more context."]
        self._log("code_agent_failed", result.to_dict(), conversation_id)
        return result

    def _inspect_project(self, result: CodeAgentResult, root) -> None:
        top = list_files(root, "*", limit=40)
        for path in top[:15]:
            if path not in result.files_inspected:
                result.files_inspected.append(path)

    def _select_context_files(self, result: CodeAgentResult, root, goal: str) -> dict[str, str]:
        from app.codebase.retrieval import HybridCodeRetriever

        context: dict[str, str] = {}
        retriever = HybridCodeRetriever()
        packed = retriever.retrieve(goal, limit=6)
        for chunk in packed.get("chunks", []):
            fp = chunk["file_path"]
            if fp in context:
                continue
            payload = read_file(root, fp, limit=8000)
            if "content" in payload:
                lines = payload["content"].splitlines()
                start = max(0, chunk.get("start_line", 1) - 1)
                end = min(len(lines), chunk.get("end_line", start + 50))
                context[fp] = "\n".join(lines[start:end])
                if fp not in result.files_inspected:
                    result.files_inspected.append(fp)
            if len(context) >= 6:
                return context

        keywords = [w for w in re.findall(r"[a-zA-Z_]{3,}", goal.lower())][:5]
        for key in ("package.json", "pyproject.toml", "tsconfig.json"):
            payload = read_file(root, key)
            if "content" in payload:
                context[key] = payload["content"]
                if key not in result.files_inspected:
                    result.files_inspected.append(key)

        for kw in keywords:
            for hit in search_files(root, kw, limit=3):
                path = hit["path"]
                if path in context:
                    continue
                payload = read_file(root, path, limit=8000)
                if "content" in payload:
                    context[path] = payload["content"]
                    if path not in result.files_inspected:
                        result.files_inspected.append(path)
                if len(context) >= 6:
                    return context
        return context

    async def _generate_patches(
        self,
        goal: str,
        context_files: dict[str, str],
        root,
        errors: list[str],
        *,
        model: str | None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Ask the model for patches. Returns (patches, diagnostic_on_failure)."""
        if not self.provider:
            return [], "No model provider is configured for the code agent."

        context_blob = ""
        for path, content in list(context_files.items())[:5]:
            context_blob += f"\n--- {path} ---\n{content[:3000]}\n"

        error_blob = "\n".join(errors[:10]) if errors else "None"
        prompt = (
            "You are a coding agent. Return ONLY JSON of this shape:\n"
            '{"patches":[{"path":"relative/path","old":"exact old text or empty for new file","new":"new text"}]}\n'
            "Rules: minimal patch, do not invent files or npm scripts, use only paths shown in context.\n"
            "For a new file, set old to an empty string. Include the full new file/section content in new.\n\n"
            f"Goal: {goal}\n"
            f"Validation errors:\n{error_blob}\n"
            f"Context:{context_blob}"
        )
        messages = [
            {"role": "system", "content": "Output valid JSON only. Never claim tests passed."},
            {"role": "user", "content": prompt},
        ]

        # Structured output (Ollama `format`) forces valid JSON — small local
        # models otherwise emit malformed JSON when a patch contains code with
        # quotes/newlines/backslashes, which silently produced "no patch".
        gen_config = XyleGenerationConfig(
            max_output_tokens=max(settings.max_output_tokens, 4096),
            temperature=0.2,
            stream=False,
            enable_thinking=False,
            response_format=PATCH_JSON_SCHEMA,
        )
        try:
            raw = await self.provider.chat(messages, model=model, stream=False, gen_config=gen_config)
        except Exception as exc:  # noqa: BLE001 - surface provider/network failure to the loop
            return [], f"Model call failed: {type(exc).__name__}: {exc}"

        text = raw if isinstance(raw, str) else ""
        if not text.strip():
            return [], "Model returned an empty response (no content)."

        data = self._parse_patch_json(text)
        if data is None:
            snippet = text.strip().replace("\n", " ")[:200]
            return [], f"Model output was not valid patch JSON. Output starts: {snippet!r}"

        patches = data.get("patches") or []
        cleaned = []
        for patch in patches:
            if not isinstance(patch, dict):
                continue
            path = patch.get("path")
            if not path:
                continue
            cleaned.append(
                {
                    "path": path,
                    "old": patch.get("old", ""),
                    "new": patch.get("new", ""),
                    "requires_approval": False,
                }
            )
        if not cleaned:
            return [], "Model returned JSON but with no usable patches (empty or missing 'path')."
        return cleaned, None

    @staticmethod
    def _parse_patch_json(text: str) -> dict[str, Any] | None:
        """Best-effort extraction of a patches JSON object from model output."""
        cleaned = text.strip()
        # Drop reasoning blocks that some models emit even with thinking off.
        cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()
        # Strip markdown code fences (```json ... ``` or ``` ... ```).
        fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL)
        if fence:
            cleaned = fence.group(1).strip()

        candidates = [cleaned]
        # Also try the outermost {...} span as a fallback.
        first = cleaned.find("{")
        last = cleaned.rfind("}")
        if first != -1 and last != -1 and last > first:
            candidates.append(cleaned[first : last + 1])

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except (json.JSONDecodeError, ValueError):
                continue
            if isinstance(parsed, dict) and "patches" in parsed:
                return parsed
        return None

    def _run_validations(self, result: CodeAgentResult, root, commands: list[str]):
        validation_results: list[ValidationResult] = []
        all_errors: list[str] = []
        passed_all = True

        for command in commands:
            run = run_command(command, str(root), timeout=settings.code_agent_command_timeout)
            result.commands_run.append(command)
            self._log("command_run", {"command": command, "exit_code": run.exit_code}, None)

            if not run.allowed:
                vr = ValidationResult(
                    command=command,
                    passed=False,
                    exit_code=run.exit_code,
                    output_summary=run.blocked_reason or "blocked",
                    unavailable=True,
                    duration_ms=run.duration_ms,
                )
                validation_results.append(vr)
                passed_all = False
                all_errors.append(run.blocked_reason or "command blocked")
                continue

            passed = run.passed
            summary = run.summary()
            vr = ValidationResult(
                command=command,
                passed=passed,
                exit_code=run.exit_code,
                output_summary=summary,
                duration_ms=run.duration_ms,
            )
            validation_results.append(vr)
            if not passed:
                passed_all = False
                all_errors.extend(parse_errors(summary))

        return passed_all, validation_results, all_errors

    def _build_summary(self, result: CodeAgentResult, *, passed: bool) -> str:
        lines = [
            f"CodeAgent status: {result.status.upper()} (retries: {result.retry_count})",
            f"Files inspected: {', '.join(result.files_inspected[:8]) or 'none'}",
            f"Files changed: {', '.join(result.files_changed) or 'none'}",
            f"Commands run: {', '.join(result.commands_run) or 'none'}",
        ]
        for vr in result.validation_results:
            status = "PASS" if vr["passed"] else "FAIL"
            lines.append(f"- {vr['command']}: {status}")
        if passed:
            lines.append("Validation passed — build/typecheck/tests confirmed by command output.")
        else:
            lines.append("Validation did not pass. Remaining errors:")
            for err in result.remaining_errors[:5]:
                lines.append(f"  • {err}")
        return "\n".join(lines)

    def _set_state(self, result: CodeAgentResult, state: CodeAgentState) -> None:
        result.state = state.value
        result.timeline.append({"state": state.value})

    def _log(self, event_type: str, payload: dict, conversation_id: str | None) -> None:
        if self.trace_logger and conversation_id:
            self.trace_logger.log(event_type, payload, conversation_id)
