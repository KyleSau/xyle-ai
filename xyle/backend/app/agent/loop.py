from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from app.agent.permissions import agent_system_prompt, check_tool_permission
from app.agent.schema import PermissionMode
from app.agent.state import agent_store
from app.agent.tools.registry import build_agent_registry
from app.config import settings
from app.generation.config import build_generation_config
from app.providers.base import get_provider
from app.research.llm import extract_json

logger = logging.getLogger("xyle.agent.loop")

_running: dict[str, asyncio.Task] = {}
_registry = build_agent_registry()


class AgentLoop:
    async def start(self, job_id: str) -> None:
        task = asyncio.create_task(self._run(job_id), name=f"agent-{job_id}")
        _running[job_id] = task
        task.add_done_callback(lambda _: _running.pop(job_id, None))

    async def _run(self, job_id: str) -> None:
        job = agent_store.get_job(job_id)
        if not job:
            return
        provider = get_provider()
        ctx: dict[str, Any] = {"job_id": job_id, "observations": [], "files_changed": [], "notes": []}
        permission_mode: PermissionMode = job.permission_mode  # type: ignore[assignment]
        observations: list[str] = []

        try:
            agent_store.update_job(job_id, status="running")
            agent_store.add_event(job_id, "thought_summary", f"Started agent task: {job.user_goal[:120]}")

            for step in range(job.max_steps):
                if agent_store.is_cancelled(job_id):
                    return
                pending = agent_store.pending_approval(job_id)
                if pending:
                    agent_store.update_job(job_id, status="waiting_for_approval")
                    return

                gen_config = build_generation_config(response_depth="balanced", stream=False)
                gen_config.max_output_tokens = 700
                gen_config.temperature = 0.2
                prompt = (
                    f"User goal:\n{job.user_goal}\n\n"
                    f"Observations so far:\n" + "\n".join(observations[-8:]) + "\n\n"
                    "Choose the next action."
                )
                messages = [
                    {"role": "system", "content": agent_system_prompt(permission_mode)},
                    {"role": "user", "content": prompt},
                ]
                text, _ = await provider.complete(messages, model=settings.model, gen_config=gen_config)
                try:
                    action = extract_json(text)
                except ValueError:
                    action = {"done": True, "summary": text[:1000]}

                if action.get("done"):
                    summary = str(action.get("summary") or "Task complete.")
                    agent_store.update_job(job_id, status="complete", result_summary=summary, step_count=step + 1)
                    agent_store.add_event(job_id, "complete", summary)
                    return

                tool_name = str(action.get("tool", "")).strip()
                args = action.get("args") or {}
                summary = str(action.get("summary") or f"Running {tool_name}")
                agent_store.add_event(job_id, "tool_call_requested", summary, {"tool": tool_name, "args": args})

                decision = check_tool_permission(tool_name, permission_mode, path=str(args.get("path", "")))
                if not decision.allowed and not decision.requires_approval:
                    observations.append(f"{tool_name} denied: {decision.reason}")
                    agent_store.add_event(job_id, "error", f"Denied {tool_name}: {decision.reason}")
                    continue

                if decision.requires_approval:
                    approval = agent_store.create_approval(job_id, tool_name, summary, {"args": args})
                    agent_store.update_job(job_id, status="waiting_for_approval")
                    agent_store.add_event(
                        job_id,
                        "approval_required",
                        f"Needs approval before {tool_name}",
                        {"approval_id": approval.id, "tool": tool_name, "args": args},
                    )
                    return

                result = await self._execute_tool(job_id, tool_name, args, ctx, summary)
                observations.append(f"{tool_name}: {json.dumps(result)[:800]}")
                agent_store.update_job(job_id, step_count=step + 1)

            agent_store.update_job(job_id, status="complete", result_summary="Reached max steps.")
            agent_store.add_event(job_id, "complete", "Reached max steps.")
        except Exception as exc:
            logger.exception("Agent job %s failed", job_id)
            agent_store.update_job(job_id, status="failed", error_message=str(exc))
            agent_store.add_event(job_id, "error", f"Agent failed: {exc}")
        finally:
            from app.agent.browser.session import close_browser_session

            await close_browser_session(job_id)

    async def _execute_tool(self, job_id: str, tool_name: str, args: dict, ctx: dict, summary: str) -> Any:
        agent_store.add_event(job_id, "tool_call_started", summary, {"tool": tool_name})
        if tool_name.startswith("browser_"):
            agent_store.add_event(job_id, "browser_action", summary, {"tool": tool_name, "args": args})
        result = await _registry.execute(tool_name, args, ctx)
        if ctx.get("files_changed"):
            agent_store.add_event(job_id, "file_changed", "Updated workspace files", {"files": ctx["files_changed"][-3:]})
        agent_store.add_event(job_id, "tool_call_completed", f"Completed {tool_name}", {"result": result})
        return result

    async def resume_after_approval(self, job_id: str, approval_id: str, approved: bool, edited_instruction: str | None = None) -> None:
        approval = agent_store.resolve_approval(approval_id, approved)
        if not approval:
            return
        if not approved:
            agent_store.update_job(job_id, status="running")
            agent_store.add_event(job_id, "error", f"User denied {approval.tool_name}")
            await self.start(job_id)
            return
        job = agent_store.get_job(job_id)
        if not job:
            return
        ctx = {"job_id": job_id, "observations": [], "files_changed": [], "notes": []}
        if edited_instruction:
            agent_store.add_event(job_id, "thought_summary", edited_instruction)
        agent_store.update_job(job_id, status="running")
        await self._execute_tool(job_id, approval.tool_name, approval.payload.get("args", {}), ctx, approval.action_summary)
        await self.start(job_id)

    def cancel(self, job_id: str) -> bool:
        job = agent_store.get_job(job_id)
        if not job or job.status in {"complete", "failed", "cancelled"}:
            return False
        agent_store.update_job(job_id, status="cancelled")
        agent_store.add_event(job_id, "error", "Agent cancelled by user")
        task = _running.get(job_id)
        if task and not task.done():
            task.cancel()
        return True


agent_loop = AgentLoop()
