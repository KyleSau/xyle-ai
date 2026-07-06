from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("xyle.agent.browser")


class PlaywrightController:
    """Optional Playwright browser controller with isolated temp context."""

    def __init__(self) -> None:
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self.available = False

    async def start(self) -> bool:
        try:
            from playwright.async_api import async_playwright

            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(headless=True)
            self._context = await self._browser.new_context()
            self._page = await self._context.new_page()
            self.available = True
            return True
        except Exception as exc:
            logger.warning("Playwright unavailable: %s", exc)
            self.available = False
            return False

    async def open_url(self, url: str) -> dict[str, Any]:
        if not self.available or not self._page:
            return {"ok": False, "error": "browser_unavailable", "url": url, "mock": True, "title": url}
        await self._page.goto(url, wait_until="domcontentloaded", timeout=15000)
        return {"ok": True, "url": self._page.url, "title": await self._page.title()}

    async def get_page_text(self) -> dict[str, Any]:
        if not self.available or not self._page:
            return {"ok": False, "text": "", "error": "browser_unavailable"}
        text = await self._page.inner_text("body")
        return {"ok": True, "text": text[:12000]}

    async def get_visible_elements(self) -> dict[str, Any]:
        if not self.available or not self._page:
            return {"ok": False, "elements": [], "error": "browser_unavailable"}
        elements = await self._page.evaluate(
            """() => Array.from(document.querySelectorAll('a,button,input,textarea,select')).slice(0,40).map((el, i) => ({
                id: 'E' + (i+1),
                tag: el.tagName.toLowerCase(),
                text: (el.innerText || el.value || el.getAttribute('aria-label') || '').slice(0,120),
                href: el.href || null
            }))"""
        )
        return {"ok": True, "elements": elements}

    async def click(self, selector: str | None = None, element_id: str | None = None) -> dict[str, Any]:
        if not self.available or not self._page:
            return {"ok": False, "error": "browser_unavailable"}
        if element_id and element_id.startswith("E"):
            idx = int(element_id[1:]) - 1
            selector = f"a,button,input,textarea,select >> nth={idx}"
        if not selector:
            raise ValueError("selector or element_id required")
        await self._page.click(selector, timeout=10000)
        return {"ok": True, "selector": selector}

    async def type_text(self, selector: str, text: str, element_id: str | None = None) -> dict[str, Any]:
        if not self.available or not self._page:
            return {"ok": False, "error": "browser_unavailable"}
        if element_id and element_id.startswith("E"):
            idx = int(element_id[1:]) - 1
            selector = f"input,textarea >> nth={idx}"
        await self._page.fill(selector, text, timeout=10000)
        return {"ok": True, "selector": selector}

    async def scroll(self, direction: str = "down") -> dict[str, Any]:
        if not self.available or not self._page:
            return {"ok": False, "error": "browser_unavailable"}
        delta = 800 if direction == "down" else -800
        await self._page.mouse.wheel(0, delta)
        return {"ok": True, "direction": direction}

    async def screenshot(self) -> dict[str, Any]:
        if not self.available or not self._page:
            return {"ok": False, "error": "browser_unavailable"}
        data = await self._page.screenshot(full_page=False)
        return {"ok": True, "bytes": len(data)}

    async def close(self) -> None:
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        self.available = False
