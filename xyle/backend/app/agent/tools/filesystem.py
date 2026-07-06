from __future__ import annotations

from pathlib import Path

from app.config import settings


def _resolve_workspace_path(raw_path: str) -> Path:
    root = settings.agent_workspace_path
    target = (root / raw_path.lstrip("/\\")).resolve()
    if root not in target.parents and target != root:
        raise PermissionError("Path escapes agent workspace")
    return target


def tool_read_workspace_file(args: dict, ctx: dict):
    path = _resolve_workspace_path(str(args.get("path", "")))
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(str(path))
    content = path.read_text(encoding="utf-8")
    return {"path": str(path.relative_to(settings.agent_workspace_path)), "content": content[:20000]}


def tool_write_workspace_file(args: dict, ctx: dict):
    path = _resolve_workspace_path(str(args.get("path", "")))
    content = str(args.get("content", ""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    ctx.setdefault("files_changed", []).append(str(path.relative_to(settings.agent_workspace_path)))
    return {"path": str(path.relative_to(settings.agent_workspace_path)), "bytes": len(content.encode("utf-8"))}


def tool_list_workspace_files(args: dict, ctx: dict):
    base = _resolve_workspace_path(str(args.get("path", ".")))
    if not base.exists():
        return {"files": []}
    if base.is_file():
        return {"files": [str(base.relative_to(settings.agent_workspace_path))]}
    files = []
    for item in base.rglob("*"):
        if item.is_file():
            files.append(str(item.relative_to(settings.agent_workspace_path)))
    return {"files": files[:200]}
