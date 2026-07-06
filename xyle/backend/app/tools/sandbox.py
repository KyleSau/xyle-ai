from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

BLOCKED_PATTERNS = (
    "os.system",
    "subprocess",
    "shutil.rmtree",
    "__import__",
    "eval(",
    "exec(",
    "open('/etc",
    "open(\"/etc",
)


def run_python_sandbox(code: str, timeout: int = 10) -> dict:
    """Run Python code in an isolated subprocess with timeout."""
    lowered = code.lower()
    for blocked in BLOCKED_PATTERNS:
        if blocked.lower() in lowered:
            return {"error": f"Blocked pattern: {blocked}", "stdout": "", "stderr": "", "exit_code": 1}

    wrapped = textwrap.dedent(code)

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as handle:
        handle.write(wrapped)
        script_path = Path(handle.name)

    env = {
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "PATH": os.environ.get("PATH", ""),
        "PYTHONIOENCODING": "utf-8",
    }

    try:
        result = subprocess.run(
            [sys.executable, "-I", "-S", str(script_path)],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=tempfile.gettempdir(),
            env=env,
        )
        return {
            "stdout": result.stdout[:10000],
            "stderr": result.stderr[:5000],
            "exit_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"error": "Execution timed out", "stdout": "", "stderr": "", "exit_code": 124}
    finally:
        script_path.unlink(missing_ok=True)
