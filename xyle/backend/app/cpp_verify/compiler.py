"""Compile C++ source with the toolchains available on the machine.

Supports GCC (``g++``, discovered on PATH) and MSVC (``cl.exe`` from Visual Studio
Build Tools, invoked through a discovered ``vcvars64.bat`` environment). Compilation
links a full console executable so the result is genuinely "buildable", not just
syntax-checked. Binaries are never executed here.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

_EXE_SUFFIX = ".exe" if os.name == "nt" else ""


@dataclass
class CompileResult:
    compiler: str
    version: str
    ok: bool
    exit_code: int | None
    output: str
    errors: list[str] = field(default_factory=list)
    exe_path: str | None = None

    def to_dict(self) -> dict:
        return {
            "compiler": self.compiler,
            "version": self.version,
            "ok": self.ok,
            "exit_code": self.exit_code,
            "errors": self.errors[:20],
        }


def _run(cmd: list[str] | str, *, cwd: str, timeout: int, shell: bool = False) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        shell=shell,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )


# --------------------------------------------------------------------------- #
# GCC / g++
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def find_gpp() -> str | None:
    return shutil.which("g++") or shutil.which("c++")


@lru_cache(maxsize=1)
def gpp_version() -> str:
    path = find_gpp()
    if not path:
        return ""
    try:
        proc = _run([path, "--version"], cwd=".", timeout=15)
        first = (proc.stdout or proc.stderr).splitlines()[0].strip()
        # "g++.EXE (GCC) 15.2.0" -> "GCC 15.2.0"; else strip the .exe from the name.
        m = re.search(r"\(GCC\)\s*([\d.]+)", first)
        if m:
            return f"GCC {m.group(1)}"
        m = re.search(r"clang version\s*([\d.]+)", first, re.I)
        if m:
            return f"clang {m.group(1)}"
        return first.replace(".EXE", "").replace(".exe", "")
    except Exception:
        return "g++"


def compile_with_gpp(source: str, *, std: str, timeout: int) -> CompileResult | None:
    gpp = find_gpp()
    if not gpp:
        return None
    with tempfile.TemporaryDirectory(prefix="xyle-cpp-") as tmp:
        src = Path(tmp) / "main.cpp"
        src.write_text(source, encoding="utf-8")
        exe = Path(tmp) / f"main{_EXE_SUFFIX}"
        cmd = [gpp, f"-std={std}", "-O0", "-Wall", "-Wextra", "-o", str(exe), str(src)]
        try:
            proc = _run(cmd, cwd=tmp, timeout=timeout)
        except subprocess.TimeoutExpired:
            return CompileResult(
                compiler="g++", version=gpp_version(), ok=False, exit_code=None,
                output=f"g++ timed out after {timeout}s", errors=[f"Compilation timed out after {timeout}s"],
            )
        output = (proc.stdout or "") + (proc.stderr or "")
        ok = proc.returncode == 0
        return CompileResult(
            compiler="g++",
            version=gpp_version(),
            ok=ok,
            exit_code=proc.returncode,
            output=output.strip(),
            errors=parse_gcc_errors(output),
            exe_path=str(exe) if ok and exe.exists() else None,
        )


def parse_gcc_errors(output: str) -> list[str]:
    errors: list[str] = []
    for line in output.splitlines():
        s = line.strip()
        if not s:
            continue
        # e.g. main.cpp:5:10: error: 'foo' was not declared in this scope
        if re.search(r":\s*(error|fatal error):", s) or re.search(r"undefined reference", s, re.I):
            errors.append(s)
    return errors[:20]


# --------------------------------------------------------------------------- #
# MSVC / cl.exe
# --------------------------------------------------------------------------- #
_MSVC_STD_MAP = {
    "c++14": "c++14",
    "c++17": "c++17",
    "c++20": "c++20",
    "c++23": "c++latest",
    "c++2b": "c++latest",
    "gnu++17": "c++17",
    "gnu++20": "c++20",
}


@lru_cache(maxsize=1)
def find_vcvars() -> str | None:
    if os.name != "nt":
        return None
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    vswhere = Path(program_files_x86) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.exists():
        return None
    try:
        proc = _run(
            [
                str(vswhere), "-latest", "-products", "*",
                "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                "-property", "installationPath",
            ],
            cwd=".", timeout=20,
        )
        install = (proc.stdout or "").strip().splitlines()
        if not install:
            return None
        vcvars = Path(install[0]) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
        return str(vcvars) if vcvars.exists() else None
    except Exception:
        return None


@lru_cache(maxsize=1)
def msvc_available() -> bool:
    return find_vcvars() is not None


@lru_cache(maxsize=1)
def msvc_version() -> str:
    """Probe cl.exe's version through vcvars (banner is suppressed during builds)."""
    vcvars = find_vcvars()
    if not vcvars:
        return "MSVC"
    try:
        with tempfile.TemporaryDirectory(prefix="xyle-cpp-ver-") as tmp:
            bat = Path(tmp) / "ver.bat"
            bat.write_text(
                "@echo off\r\n" f'call "{vcvars}" >nul\r\n' "cl\r\n", encoding="utf-8"
            )
            proc = _run(["cmd", "/c", str(bat)], cwd=tmp, timeout=30)
        out = (proc.stdout or "") + (proc.stderr or "")
        return _msvc_version_from_output(out)
    except Exception:
        return "MSVC"


def compile_with_msvc(source: str, *, std: str, timeout: int) -> CompileResult | None:
    vcvars = find_vcvars()
    if not vcvars:
        return None
    msvc_std = _MSVC_STD_MAP.get(std.lower(), "c++20")
    with tempfile.TemporaryDirectory(prefix="xyle-cpp-") as tmp:
        src = Path(tmp) / "main.cpp"
        src.write_text(source, encoding="utf-8")
        exe = Path(tmp) / "main.exe"
        # A batch file avoids nested-quote hell when chaining vcvars + cl through cmd.
        bat = Path(tmp) / "build.bat"
        bat.write_text(
            "@echo off\r\n"
            f'call "{vcvars}" >nul\r\n'
            f'cl /nologo /EHsc /std:{msvc_std} /Fe:"{exe}" "{src}"\r\n'
            "exit /b %ERRORLEVEL%\r\n",
            encoding="utf-8",
        )
        try:
            proc = _run(["cmd", "/c", str(bat)], cwd=tmp, timeout=timeout)
        except subprocess.TimeoutExpired:
            return CompileResult(
                compiler="cl (MSVC)", version="MSVC", ok=False, exit_code=None,
                output=f"cl timed out after {timeout}s", errors=[f"Compilation timed out after {timeout}s"],
            )
        output = (proc.stdout or "") + (proc.stderr or "")
        ok = proc.returncode == 0 and exe.exists()
        version = _msvc_version_from_output(output)
        if version == "MSVC (VS Build Tools)":
            version = msvc_version()
        return CompileResult(
            compiler="cl (MSVC)",
            version=version,
            ok=ok,
            exit_code=proc.returncode,
            output=output.strip(),
            errors=parse_msvc_errors(output),
            exe_path=str(exe) if ok else None,
        )


def _msvc_version_from_output(output: str) -> str:
    m = re.search(r"Microsoft \(R\) C/C\+\+ Optimizing Compiler Version ([\d.]+)", output)
    return f"MSVC {m.group(1)}" if m else "MSVC (VS Build Tools)"


def parse_msvc_errors(output: str) -> list[str]:
    errors: list[str] = []
    for line in output.splitlines():
        s = line.strip()
        if not s:
            continue
        # e.g. main.cpp(5): error C2065: 'foo': undeclared identifier
        if re.search(r"\b(error|fatal error)\s+(C|LNK)\d+", s) or re.search(r":\s*fatal error", s, re.I):
            errors.append(s)
    return errors[:20]


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #
def available_compilers() -> list[str]:
    found: list[str] = []
    if find_gpp():
        found.append("gpp")
    if msvc_available():
        found.append("msvc")
    return found


def select_compilers(prefer: str) -> list[str]:
    """Resolve the ``cpp_prefer_compiler`` setting to a concrete ordered list."""
    found = available_compilers()
    prefer = (prefer or "auto").lower()
    if prefer == "gpp":
        return [c for c in found if c == "gpp"]
    if prefer == "msvc":
        return [c for c in found if c == "msvc"]
    if prefer == "both":
        return found
    # auto: prefer g++, else msvc — a single compiler is enough to verify.
    if "gpp" in found:
        return ["gpp"]
    if "msvc" in found:
        return ["msvc"]
    return []


def compile_one(kind: str, source: str, *, std: str, timeout: int) -> CompileResult | None:
    if kind == "gpp":
        return compile_with_gpp(source, std=std, timeout=timeout)
    if kind == "msvc":
        return compile_with_msvc(source, std=std, timeout=timeout)
    return None
