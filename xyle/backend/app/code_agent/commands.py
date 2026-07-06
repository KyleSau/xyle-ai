from __future__ import annotations

import re
import subprocess
import time
from dataclasses import dataclass

ALLOWLIST: tuple[str, ...] = (
    # Repo-level verification runner (preferred single entry point).
    r"^node scripts[\\/]verify\.mjs(\s|$)",
    r"^npm run verify(:\w+)?$",
    r"^npm test$",
    r"^npm run test$",
    r"^npm run build$",
    r"^npm run typecheck$",
    r"^npm run lint$",
    r"^pnpm test$",
    r"^pnpm run test$",
    r"^pnpm run build$",
    r"^pnpm run typecheck$",
    r"^pnpm run lint$",
    r"^yarn test$",
    r"^yarn run test$",
    r"^yarn build$",
    r"^yarn typecheck$",
    r"^yarn lint$",
    r"^bun test$",
    r"^bun run build$",
    r"^pytest(\s|$)",
    r"^python -m pytest(\s|$)",
    r"^python -m compileall(\s|$)",
    r"^ruff check(\s|$)",
    r"^mypy(\s|$)",
    r"^dotnet build(\s|$)",
    r"^dotnet test(\s|$)",
)

BLOCKED_PATTERNS: tuple[str, ...] = (
    r"rm\s+-rf",
    r"del\s+/",
    r"format\s+c:",
    r"mkfs",
    r"shutdown",
    r"npm install",
    r"pnpm install",
    r"yarn install",
    r"pip install",
)

ALLOWLIST_RES = [re.compile(p, re.IGNORECASE) for p in ALLOWLIST]
BLOCKED_RES = [re.compile(p, re.IGNORECASE) for p in BLOCKED_PATTERNS]


@dataclass
class CommandRunResult:
    command: str
    allowed: bool
    exit_code: int | None
    stdout: str
    stderr: str
    blocked_reason: str | None = None
    duration_ms: float | None = None

    @property
    def passed(self) -> bool:
        return self.allowed and self.exit_code == 0

    def summary(self, limit: int = 1200) -> str:
        text = (self.stdout or "") + ("\n" + self.stderr if self.stderr else "")
        text = text.strip()
        if not text:
            return f"exit_code={self.exit_code}"
        return text[:limit]


def is_command_allowed(command: str) -> tuple[bool, str | None]:
    cmd = command.strip()
    for pattern in BLOCKED_RES:
        if pattern.search(cmd):
            return False, "Blocked destructive or install command"
    if not any(p.match(cmd) for p in ALLOWLIST_RES):
        return False, "Command not in allowlist"
    return True, None


def run_command(command: str, cwd: str, timeout: int = 120) -> CommandRunResult:
    allowed, reason = is_command_allowed(command)
    if not allowed:
        return CommandRunResult(command, False, None, "", "", blocked_reason=reason)
    started = time.perf_counter()
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return CommandRunResult(
            command,
            True,
            proc.returncode,
            proc.stdout or "",
            proc.stderr or "",
            duration_ms=(time.perf_counter() - started) * 1000,
        )
    except subprocess.TimeoutExpired:
        return CommandRunResult(
            command, True, 124, "", "Command timed out", duration_ms=(time.perf_counter() - started) * 1000
        )
    except OSError as exc:
        return CommandRunResult(
            command, True, 1, "", str(exc), duration_ms=(time.perf_counter() - started) * 1000
        )
