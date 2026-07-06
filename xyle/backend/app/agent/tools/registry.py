from __future__ import annotations

from app.agent.tools.base import AgentToolRegistry, AgentToolSpec
from app.agent.tools.browser import (
    tool_browser_click,
    tool_browser_close,
    tool_browser_get_page_text,
    tool_browser_get_visible_elements,
    tool_browser_open_url,
    tool_browser_screenshot,
    tool_browser_scroll,
    tool_browser_type,
)
from app.agent.tools.filesystem import tool_list_workspace_files, tool_read_workspace_file, tool_write_workspace_file
from app.agent.tools.notes import tool_create_note
from app.agent.tools.web_read import tool_web_read
from app.agent.tools.web_search import tool_web_search


def build_agent_registry() -> AgentToolRegistry:
    registry = AgentToolRegistry()
    specs = [
        AgentToolSpec("web_search", "Search the web", tool_web_search, "safe_read"),
        AgentToolSpec("web_read", "Read a web page", tool_web_read, "safe_read"),
        AgentToolSpec("create_note", "Create a markdown note in workspace", tool_create_note, "workspace_write"),
        AgentToolSpec("read_workspace_file", "Read a workspace file", tool_read_workspace_file, "safe_read"),
        AgentToolSpec("write_workspace_file", "Write a workspace file", tool_write_workspace_file, "workspace_write"),
        AgentToolSpec("list_workspace_files", "List workspace files", tool_list_workspace_files, "safe_read"),
        AgentToolSpec("browser_open_url", "Open a browser URL", tool_browser_open_url, "external_action"),
        AgentToolSpec("browser_get_page_text", "Get current page text", tool_browser_get_page_text, "safe_read"),
        AgentToolSpec("browser_get_visible_elements", "List visible page elements", tool_browser_get_visible_elements, "safe_read"),
        AgentToolSpec("browser_click", "Click a page element", tool_browser_click, "external_action"),
        AgentToolSpec("browser_type", "Type into a page element", tool_browser_type, "external_action"),
        AgentToolSpec("browser_scroll", "Scroll the page", tool_browser_scroll, "safe_read"),
        AgentToolSpec("browser_screenshot", "Capture screenshot", tool_browser_screenshot, "safe_read"),
        AgentToolSpec("browser_close", "Close browser session", tool_browser_close, "safe_read"),
    ]
    for spec in specs:
        registry.register(spec)
    return registry
