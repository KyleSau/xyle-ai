#!/usr/bin/env node
/**
 * Cross-platform project verification runner.
 *
 * Runs the important checks for this monorepo in order and fails fast on the
 * first error (unless --no-fail-fast). Designed to be the single command an AI
 * agent (or human) runs before claiming a coding task is complete.
 *
 * Projects:
 *   - xyle/frontend  (Next.js): typecheck, lint, build
 *   - xyle/backend   (FastAPI): pytest, ruff/mypy if installed
 *   - root           (exile-ai Python): pytest, only with --all (heavy deps)
 *
 * Usage:
 *   node scripts/verify.mjs [options]
 *
 * Options:
 *   --frontend-only   Only run the frontend checks.
 *   --backend-only    Only run the xyle backend checks.
 *   --quick           Skip the (slow) frontend production build.
 *   --all             Also run the root exile-ai Python test suite.
 *   --no-fail-fast    Run every check even after one fails.
 *   --json            Emit a machine-readable JSON summary as the last line.
 *
 * Exit code: 0 if all required checks passed (skipped checks do not fail),
 *            non-zero otherwise.
 */

import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(__dirname, "..");
const isWindows = process.platform === "win32";

// Hard ceiling per check so a hanging command (e.g. a test that waits on a
// live service) fails loudly instead of blocking verification forever.
const TIMEOUT_MS = Number(process.env.VERIFY_TIMEOUT_MS) || 900_000;

const args = new Set(process.argv.slice(2));
const opt = {
  frontendOnly: args.has("--frontend-only"),
  backendOnly: args.has("--backend-only"),
  quick: args.has("--quick"),
  all: args.has("--all"),
  failFast: !args.has("--no-fail-fast"),
  json: args.has("--json"),
};

const C = {
  reset: "\x1b[0m",
  bold: "\x1b[1m",
  dim: "\x1b[2m",
  red: "\x1b[31m",
  green: "\x1b[32m",
  yellow: "\x1b[33m",
  cyan: "\x1b[36m",
};
const color = (c, s) => (opt.json ? s : `${c}${s}${C.reset}`);

const frontendDir = join(repoRoot, "xyle", "frontend");
const backendDir = join(repoRoot, "xyle", "backend");

/** Resolve the backend virtualenv python, falling back to system python. */
function backendPython() {
  const venvWin = join(backendDir, ".venv", "Scripts", "python.exe");
  const venvPosix = join(backendDir, ".venv", "bin", "python");
  if (isWindows && existsSync(venvWin)) return venvWin;
  if (!isWindows && existsSync(venvPosix)) return venvPosix;
  return isWindows ? "python" : "python3";
}

/** True if ESLint is actually configured for the frontend. `next lint` with no
 * config drops into an interactive setup prompt, so we must not run it blindly. */
function frontendLintConfigured() {
  const candidates = [
    ".eslintrc",
    ".eslintrc.js",
    ".eslintrc.cjs",
    ".eslintrc.json",
    ".eslintrc.yaml",
    ".eslintrc.yml",
    "eslint.config.js",
    "eslint.config.mjs",
    "eslint.config.cjs",
  ];
  if (candidates.some((f) => existsSync(join(frontendDir, f)))) return true;
  try {
    const pkg = JSON.parse(readFileSync(join(frontendDir, "package.json"), "utf-8"));
    return Boolean(pkg.eslintConfig);
  } catch {
    return false;
  }
}

/** True if `<python> -m <module> --version` succeeds (i.e. tool is installed). */
function pythonModuleAvailable(python, moduleName) {
  const probe = spawnSync(python, ["-m", moduleName, "--version"], {
    cwd: backendDir,
    shell: false,
    stdio: "ignore",
  });
  return probe.status === 0;
}

/**
 * Build the ordered list of checks. Each check declares whether it is optional
 * (optional checks that cannot run are reported as "skipped", never "failed").
 */
function buildChecks() {
  const checks = [];
  const runFrontend = !opt.backendOnly;
  const runBackend = !opt.frontendOnly;

  if (runFrontend) {
    if (existsSync(join(frontendDir, "package.json"))) {
      checks.push({ name: "frontend: typecheck", cwd: frontendDir, cmd: "npm", argv: ["run", "typecheck"], shell: true });
      if (frontendLintConfigured()) {
        checks.push({ name: "frontend: lint", cwd: frontendDir, cmd: "npm", argv: ["run", "lint"], shell: true });
      } else {
        checks.push({ name: "frontend: lint", skip: "skipped (ESLint not configured)" });
      }
      if (!opt.quick) {
        // Build into a separate distDir so we never corrupt a running
        // `next dev` server's .next cache (they cannot share .next on Windows).
        checks.push({
          name: "frontend: build",
          cwd: frontendDir,
          cmd: "npm",
          argv: ["run", "build"],
          shell: true,
          env: { NEXT_DIST_DIR: ".next-verify" },
        });
      } else {
        checks.push({ name: "frontend: build", skip: "skipped (--quick)" });
      }
    } else {
      checks.push({ name: "frontend", skip: "skipped (xyle/frontend not found)" });
    }
  }

  if (runBackend) {
    if (existsSync(join(backendDir, "pytest.ini")) || existsSync(join(backendDir, "tests"))) {
      const py = backendPython();
      checks.push({ name: "backend: pytest", cwd: backendDir, cmd: py, argv: ["-m", "pytest", "-q"], shell: false });
      if (pythonModuleAvailable(py, "ruff")) {
        checks.push({ name: "backend: ruff", cwd: backendDir, cmd: py, argv: ["-m", "ruff", "check", "."], shell: false });
      } else {
        checks.push({ name: "backend: ruff", skip: "skipped (ruff not installed)" });
      }
      if (pythonModuleAvailable(py, "mypy")) {
        checks.push({ name: "backend: mypy", cwd: backendDir, cmd: py, argv: ["-m", "mypy", "app"], shell: false });
      } else {
        checks.push({ name: "backend: mypy", skip: "skipped (mypy not installed)" });
      }
    } else {
      checks.push({ name: "backend", skip: "skipped (xyle/backend not found)" });
    }
  }

  if (opt.all) {
    if (existsSync(join(repoRoot, "pyproject.toml")) && existsSync(join(repoRoot, "tests"))) {
      const py = isWindows ? "python" : "python3";
      checks.push({ name: "root: pytest", cwd: repoRoot, cmd: py, argv: ["-m", "pytest", "-q"], shell: false, optional: true });
    }
  }

  return checks;
}

function runCheck(check) {
  if (check.skip) {
    console.log(`\n${color(C.yellow, "○")} ${color(C.bold, check.name)} — ${check.skip}`);
    return { name: check.name, status: "skipped", reason: check.skip, durationMs: 0 };
  }

  const cmdline = `${check.cmd} ${check.argv.join(" ")}`;
  console.log(`\n${color(C.cyan, "▶")} ${color(C.bold, check.name)}`);
  console.log(`${color(C.dim, `  $ ${cmdline}  (cwd: ${check.cwd})`)}`);

  const started = Date.now();
  // Inherit stdio so the user sees real-time tool output; we rely on exit code.
  const res = spawnSync(check.cmd, check.argv, {
    cwd: check.cwd,
    shell: check.shell ?? false,
    stdio: opt.json ? "pipe" : "inherit",
    encoding: "utf-8",
    timeout: TIMEOUT_MS,
    env: check.env ? { ...process.env, ...check.env } : process.env,
  });
  const durationMs = Date.now() - started;

  const timedOut = res.error != null && (res.error.code === "ETIMEDOUT" || res.signal === "SIGTERM");
  const spawnFailed = res.error != null && !timedOut;
  const passed = !res.error && res.status === 0;
  const status = passed ? "passed" : check.optional ? "skipped" : "failed";

  const secs = (durationMs / 1000).toFixed(1);
  if (passed) {
    console.log(`${color(C.green, "  ✓ passed")} ${color(C.dim, `(${secs}s)`)}`);
  } else if (status === "skipped") {
    console.log(`${color(C.yellow, "  ○ optional check failed, not blocking")} ${color(C.dim, `(${secs}s)`)}`);
  } else {
    const why = timedOut
      ? `timed out after ${(TIMEOUT_MS / 1000).toFixed(0)}s`
      : spawnFailed
        ? `could not start (${res.error.message})`
        : `exit code ${res.status}`;
    console.log(`${color(C.red, `  ✗ failed — ${why}`)} ${color(C.dim, `(${secs}s)`)}`);
  }

  return {
    name: check.name,
    status,
    command: cmdline,
    exitCode: spawnFailed ? null : res.status,
    durationMs,
    output: opt.json ? `${res.stdout ?? ""}${res.stderr ?? ""}`.slice(-4000) : undefined,
  };
}

function main() {
  const checks = buildChecks();
  const results = [];
  let failed = false;

  console.log(color(C.bold, "Running project verification…"));

  for (const check of checks) {
    const result = runCheck(check);
    results.push(result);
    if (result.status === "failed") {
      failed = true;
      if (opt.failFast) {
        console.log(color(C.yellow, "\nStopping early (fail-fast). Use --no-fail-fast to run all checks."));
        break;
      }
    }
  }

  // Final summary.
  console.log(`\n${color(C.bold, "── Verification summary ──")}`);
  for (const r of results) {
    const mark =
      r.status === "passed" ? color(C.green, "PASS") : r.status === "skipped" ? color(C.yellow, "SKIP") : color(C.red, "FAIL");
    const secs = r.durationMs ? ` (${(r.durationMs / 1000).toFixed(1)}s)` : "";
    const note = r.reason ? ` — ${r.reason}` : "";
    console.log(`  ${mark}  ${r.name}${secs}${note}`);
  }

  if (opt.json) {
    console.log("__VERIFY_JSON__" + JSON.stringify({ passed: !failed, results }));
  }

  if (failed) {
    console.log(color(C.red, "\nVerification FAILED. Fix the errors above and re-run."));
    process.exit(1);
  }
  console.log(color(C.green, "\nVerification PASSED."));
  process.exit(0);
}

main();
