from __future__ import annotations

import json
import re
from pathlib import Path


NODE_SCRIPT_PRIORITY = ("typecheck", "lint", "test", "build")
PYTHON_COMMANDS = (
    ("pytest", "pytest"),
    ("ruff check .", "ruff check"),
    ("mypy .", "mypy"),
    ("python -m compileall .", "python -m compileall"),
)
DOTNET_COMMANDS = ("dotnet build", "dotnet test")


def detect_package_manager(root: Path) -> str:
    if (root / "pnpm-lock.yaml").exists():
        return "pnpm"
    if (root / "yarn.lock").exists():
        return "yarn"
    if (root / "bun.lockb").exists() or (root / "bun.lock").exists():
        return "bun"
    if (root / "package-lock.json").exists() or (root / "package.json").exists():
        return "npm"
    return "npm"


def discover_node_commands(root: Path) -> list[str]:
    pkg_path = root / "package.json"
    if not pkg_path.exists():
        return []
    try:
        data = json.loads(pkg_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    scripts = data.get("scripts") or {}
    pm = detect_package_manager(root)
    commands: list[str] = []
    for script_name in NODE_SCRIPT_PRIORITY:
        if script_name not in scripts:
            continue
        if pm == "npm":
            commands.append(f"npm run {script_name}")
        elif pm == "pnpm":
            commands.append(f"pnpm run {script_name}" if script_name != "test" else "pnpm test")
        elif pm == "yarn":
            commands.append(f"yarn {script_name}")
        elif pm == "bun":
            commands.append(f"bun run {script_name}" if script_name != "test" else "bun test")
    return commands


def discover_python_commands(root: Path) -> list[str]:
    if not any((root / name).exists() for name in ("pyproject.toml", "requirements.txt", "setup.py")):
        return []
    commands: list[str] = []
    for cmd, _label in PYTHON_COMMANDS:
        if cmd.startswith("pytest") and not any((root / p).exists() for p in ("tests", "test")):
            continue
        commands.append(cmd)
    return commands


def discover_dotnet_commands(root: Path) -> list[str]:
    if not any(root.glob("*.sln")) and not any(root.glob("**/*.csproj")):
        return []
    return list(DOTNET_COMMANDS)


def discover_verify_runner(root: Path) -> tuple[str | None, str | None]:
    """Detect a repo-level verification runner.

    Returns (command, inspected_file). Preferring a single unified runner lets
    the code agent verify multi-project monorepos (e.g. nested frontend/backend)
    with one command instead of trying to guess per-directory commands from the
    repo root.
    """
    verify_mjs = root / "scripts" / "verify.mjs"
    if verify_mjs.exists():
        return "node scripts/verify.mjs", "scripts/verify.mjs"

    pkg = root / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
        if "verify" in (data.get("scripts") or {}):
            return "npm run verify", "package.json"
    return None, None


def discover_validation_commands(root: Path) -> tuple[list[str], str, list[str]]:
    """Return commands, project type, and config files inspected."""
    inspected: list[str] = []
    commands: list[str] = []
    project_type = "generic"

    # A unified verify runner is the single source of truth when available.
    verify_cmd, verify_file = discover_verify_runner(root)
    if verify_cmd:
        return [verify_cmd], "verify-runner", [verify_file] if verify_file else []

    if (root / "package.json").exists():
        project_type = "node"
        inspected.append("package.json")
        commands.extend(discover_node_commands(root))

    if any((root / name).exists() for name in ("pyproject.toml", "requirements.txt", "setup.py")):
        project_type = "python" if project_type == "generic" else project_type + "+python"
        for name in ("pyproject.toml", "requirements.txt", "setup.py"):
            if (root / name).exists():
                inspected.append(name)
        commands.extend(discover_python_commands(root))

    if any(root.glob("**/*.csproj")) or any(root.glob("*.sln")):
        project_type = "dotnet" if project_type == "generic" else project_type + "+dotnet"
        for path in list(root.glob("*.sln"))[:1]:
            inspected.append(path.name)
        commands.extend(discover_dotnet_commands(root))

    readme = root / "README.md"
    if not commands and readme.exists():
        inspected.append("README.md")
        project_type = "generic"

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for cmd in commands:
        if cmd not in seen:
            seen.add(cmd)
            unique.append(cmd)
    return unique, project_type, inspected


def parse_errors(output: str) -> list[str]:
    lines = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if re.search(r"error TS\d+|ERROR|FAILED|SyntaxError|ModuleNotFoundError|error:", stripped, re.I):
            lines.append(stripped)
    if not lines and output.strip():
        lines.append(output.strip()[:500])
    return lines[:20]
