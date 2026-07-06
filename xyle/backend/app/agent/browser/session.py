from __future__ import annotations

from app.agent.browser.playwright_controller import PlaywrightController

_browser_sessions: dict[str, PlaywrightController] = {}


async def get_browser_session(job_id: str) -> PlaywrightController:
    if job_id not in _browser_sessions:
        controller = PlaywrightController()
        await controller.start()
        _browser_sessions[job_id] = controller
    return _browser_sessions[job_id]


async def close_browser_session(job_id: str) -> None:
    controller = _browser_sessions.pop(job_id, None)
    if controller:
        await controller.close()
