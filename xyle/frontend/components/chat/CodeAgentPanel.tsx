"use client";

import type { CodeAgentResult } from "@/lib/types";
import { cn } from "@/lib/utils";

type CodeAgentPanelProps = {
  result: CodeAgentResult;
};

function statusColor(status: CodeAgentResult["status"]) {
  if (status === "passed") return "text-emerald-400 border-emerald-900/60 bg-emerald-950/30";
  if (status === "blocked") return "text-amber-400 border-amber-900/60 bg-amber-950/30";
  return "text-rose-400 border-rose-900/60 bg-rose-950/30";
}

// Ordered build pipeline steps the agent moves through.
const STEPS: Array<{ key: string; label: string }> = [
  { key: "planning", label: "Planning" },
  { key: "inspecting", label: "Inspecting" },
  { key: "editing", label: "Editing files" },
  { key: "validating", label: "Verifying" },
  { key: "fixing", label: "Fixing errors" },
];

const TERMINAL: Record<string, { label: string; cls: string }> = {
  passed: { label: "Passed", cls: "bg-emerald-500/20 text-emerald-300" },
  failed: { label: "Failed", cls: "bg-rose-500/20 text-rose-300" },
  blocked: { label: "Blocked", cls: "bg-amber-500/20 text-amber-300" },
};

function formatDuration(ms?: number | null) {
  if (!ms || ms <= 0) return null;
  if (ms < 1000) return `${Math.round(ms)}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function StepStrip({ result }: { result: CodeAgentResult }) {
  const reached = new Set((result.timeline ?? []).map((t) => t.state));
  reached.add(result.state);
  const terminal = TERMINAL[result.status];
  return (
    <div className="mb-3 flex flex-wrap items-center gap-1.5">
      {STEPS.map((step) => {
        const active = reached.has(step.key);
        return (
          <span
            key={step.key}
            className={cn(
              "rounded-full px-2 py-0.5 text-[11px]",
              active ? "bg-zinc-700/70 text-zinc-100" : "bg-zinc-900/50 text-zinc-500",
            )}
          >
            {step.label}
          </span>
        );
      })}
      {terminal && (
        <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", terminal.cls)}>{terminal.label}</span>
      )}
    </div>
  );
}

function CommandRow({ vr }: { vr: CodeAgentResult["validation_results"][number] }) {
  const skipped = vr.skipped || vr.unavailable;
  const mark = skipped ? "SKIP" : vr.passed ? "PASS" : "FAIL";
  const markCls = skipped
    ? "bg-amber-500/20 text-amber-300"
    : vr.passed
      ? "bg-emerald-500/20 text-emerald-300"
      : "bg-rose-500/20 text-rose-300";
  const duration = formatDuration(vr.duration_ms);
  const hasOutput = Boolean(vr.output_summary && vr.output_summary.trim());

  return (
    <li className="rounded-lg border border-zinc-800/70 bg-zinc-950/40">
      <div className="flex items-center gap-2 px-2.5 py-1.5">
        <span className={cn("rounded px-1.5 py-0.5 text-[10px] font-semibold", markCls)}>{mark}</span>
        <code className="flex-1 truncate text-[12px] text-zinc-200">{vr.command}</code>
        {typeof vr.exit_code === "number" && !skipped && (
          <span className="text-[10px] text-zinc-500">exit {vr.exit_code}</span>
        )}
        {duration && <span className="text-[10px] text-zinc-500">{duration}</span>}
      </div>
      {hasOutput && (
        <details className="border-t border-zinc-800/70 px-2.5 py-1.5">
          <summary className="cursor-pointer text-[11px] text-zinc-400 hover:text-zinc-200">Output</summary>
          <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-words text-[11px] leading-relaxed text-zinc-400">
            {vr.output_summary}
          </pre>
        </details>
      )}
    </li>
  );
}

export function CodeAgentPanel({ result }: CodeAgentPanelProps) {
  return (
    <div className={cn("mt-4 rounded-xl border px-4 py-3 text-xs", statusColor(result.status))}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="font-semibold uppercase tracking-wide">CodeAgent</span>
        <span className="rounded-full bg-zinc-900/60 px-2 py-0.5 text-zinc-300">fix attempts: {result.retry_count}</span>
        <span className="rounded-full bg-zinc-900/60 px-2 py-0.5 text-zinc-300">status: {result.status}</span>
      </div>

      <StepStrip result={result} />

      <div className="grid gap-3 text-zinc-300 md:grid-cols-2">
        <div>
          <p className="mb-1 font-medium text-zinc-400">Files inspected</p>
          <p className="break-words">{result.files_inspected.slice(0, 8).join(", ") || "none"}</p>
        </div>
        <div>
          <p className="mb-1 font-medium text-zinc-400">Files changed</p>
          <p className="break-words">{result.files_changed.join(", ") || "none"}</p>
        </div>
      </div>

      <div className="mt-3">
        <p className="mb-1 font-medium text-zinc-400">Verification</p>
        {result.validation_results.length === 0 ? (
          <p className="text-zinc-400">No verification command available — build not confirmed.</p>
        ) : (
          <ul className="space-y-1.5">
            {result.validation_results.map((vr) => (
              <CommandRow key={vr.command} vr={vr} />
            ))}
          </ul>
        )}
      </div>

      {result.remaining_errors.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 font-medium text-zinc-400">Remaining errors</p>
          <ul className="list-disc space-y-1 pl-4">
            {result.remaining_errors.slice(0, 5).map((err) => (
              <li key={err}>{err}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
