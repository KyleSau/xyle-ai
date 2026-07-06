from __future__ import annotations

from typing import Any

from app.agent.browser.session import close_browser_session, get_browser_session


async def tool_browser_open_url(args: dict, ctx: dict):
    url = str(args.get("url", "")).strip()
    browser = await get_browser_session(ctx["job_id"])
    result = await browser.open_url(url)
    ctx["browser_url"] = result.get("url", url)
    return result


async def tool_browser_get_page_text(args: dict, ctx: dict):
    browser = await get_browser_session(ctx["job_id"])
    return await browser.get_page_text()


async def tool_browser_get_visible_elements(args: dict, ctx: dict):
    browser = await get_browser_session(ctx["job_id"])
    return await browser.get_visible_elements()


async def tool_browser_click(args: dict, ctx: dict):
    browser = await get_browser_session(ctx["job_id"])
    return await browser.click(selector=args.get("selector"), element_id=args.get("element_id"))


async def tool_browser_type(args: dict, ctx: dict):
    browser = await get_browser_session(ctx["job_id"])
    return await browser.type_text(
        selector=str(args.get("selector", "")),
        text=str(args.get("text", "")),
        element_id=args.get("element_id"),
    )


async def tool_browser_scroll(args: dict, ctx: dict):
    browser = await get_browser_session(ctx["job_id"])
    return await browser.scroll(str(args.get("direction", "down")))


async def tool_browser_screenshot(args: dict, ctx: dict):
    browser = await get_browser_session(ctx["job_id"])
    return await browser.screenshot()


async def tool_browser_close(args: dict, ctx: dict):
    await close_browser_session(ctx["job_id"])
    return {"ok": True}
