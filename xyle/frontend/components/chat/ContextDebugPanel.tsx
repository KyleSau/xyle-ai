"use client";

import type { ContextDebugInfo } from "@/lib/types";
import { cn } from "@/lib/utils";

type ContextDebugPanelProps = {
  debug: ContextDebugInfo;
};

export function ContextDebugPanel({ debug }: ContextDebugPanelProps) {
  if (!debug) return null;
  return (
    <details className="mt-4 rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-3 text-xs text-zinc-300">
      <summary className="cursor-pointer font-medium text-zinc-400">Context debug</summary>
      <div className="mt-3 grid gap-2 md:grid-cols-2">
        <p>
          <span className="text-zinc-500">Provider:</span> {debug.provider} / {debug.model}
        </p>
        <p>
          <span className="text-zinc-500">Role:</span> {debug.model_role || "chat"}
        </p>
        <p>
          <span className="text-zinc-500">Tokens:</span> {debug.estimated_tokens}
        </p>
        <p>
          <span className="text-zinc-500">Effort:</span> {debug.effort}
        </p>
      </div>
      {debug.retrieved_code_chunks && debug.retrieved_code_chunks.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 font-medium text-zinc-400">Code chunks</p>
          <ul className="space-y-1">
            {debug.retrieved_code_chunks.slice(0, 5).map((c) => (
              <li key={`${c.file_path}-${c.start_line}`}>
                {c.file_path}:{c.start_line}-{c.end_line} {c.reason ? `(${c.reason})` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}
      {debug.prompt_versions && (
        <p className="mt-3">
          <span className="text-zinc-500">Prompts:</span> {Object.entries(debug.prompt_versions).map(([k, v]) => `${k}@${v}`).join(", ")}
        </p>
      )}
    </details>
  );
}
