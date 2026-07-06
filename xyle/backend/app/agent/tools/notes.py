from __future__ import annotations

from pathlib import Path

from app.config import settings


def tool_create_note(args: dict, ctx: dict):
    markdown = str(args.get("markdown", "")).strip()
    if not markdown:
        raise ValueError("markdown is required")
    notes_dir = settings.agent_workspace_path / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    idx = len(list(notes_dir.glob("*.md"))) + 1
    path = notes_dir / f"note-{idx}.md"
    path.write_text(markdown, encoding="utf-8")
    ctx.setdefault("files_changed", []).append(str(path.relative_to(settings.agent_workspace_path)))
    return {"path": str(path.relative_to(settings.agent_workspace_path)), "preview": markdown[:400]}
