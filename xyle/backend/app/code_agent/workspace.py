from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


def resolve_path(workspace_root: Path, relative: str) -> Path:
    root = workspace_root.resolve()
    target = (root / relative).resolve()
    if root not in target.parents and target != root:
        raise ValueError("Path escapes workspace")
    return target


def list_files(workspace_root: Path, pattern: str = "**/*", limit: int = 200) -> list[str]:
    root = workspace_root.resolve()
    files: list[str] = []
    for path in root.glob(pattern):
        if not path.is_file():
            continue
        if any(part in {".git", "node_modules", ".venv", "__pycache__", ".next"} for part in path.parts):
            continue
        rel = str(path.relative_to(root)).replace("\\", "/")
        files.append(rel)
        if len(files) >= limit:
            break
    return sorted(files)


def read_file(workspace_root: Path, relative: str, limit: int = 20000) -> dict:
    try:
        path = resolve_path(workspace_root, relative)
    except ValueError as exc:
        return {"error": str(exc)}
    if not path.exists() or not path.is_file():
        return {"error": "File not found", "path": relative}
    content = path.read_text(encoding="utf-8", errors="replace")
    return {"path": relative, "content": content[:limit]}


def search_files(workspace_root: Path, query: str, limit: int = 20) -> list[dict]:
    root = workspace_root.resolve()
    hits: list[dict] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in {".git", "node_modules", ".venv", "__pycache__", ".next"} for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if query.lower() in text.lower():
            rel = str(path.relative_to(root)).replace("\\", "/")
            idx = text.lower().find(query.lower())
            snippet = text[max(0, idx - 40) : idx + 120].replace("\n", " ")
            hits.append({"path": rel, "snippet": snippet})
            if len(hits) >= limit:
                break
    return hits


def apply_patch(workspace_root: Path, path: str, old_text: str, new_text: str) -> dict:
    try:
        target = resolve_path(workspace_root, path)
    except ValueError as exc:
        return {"error": str(exc), "path": path}
    if not target.exists():
        if old_text:
            return {"error": "File not found for replacement", "path": path}
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(new_text, encoding="utf-8")
        return {"path": path, "created": True}

    content = target.read_text(encoding="utf-8")
    if old_text not in content:
        return {"error": "Old text not found in file", "path": path}
    updated = content.replace(old_text, new_text, 1)
    target.write_text(updated, encoding="utf-8")
    return {"path": path, "updated": True}


def get_git_diff(workspace_root: Path) -> dict:
    root = workspace_root.resolve()
    if not (root / ".git").exists():
        return {"diff": "", "note": "Not a git repository"}
    proc = subprocess.run(
        ["git", "diff", "--no-color"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    return {"diff": (proc.stdout or "")[:20000], "exit_code": proc.returncode}
