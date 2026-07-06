"use client";

import type { GenerationMetadata } from "@/lib/types";

type ResponseDebugPanelProps = {
  generation?: GenerationMetadata;
  model?: string;
  provider?: string;
};

export function ResponseDebugPanel({ generation, model, provider }: ResponseDebugPanelProps) {
  if (!generation) return null;

  return (
    <details className="mt-3 rounded-lg border border-zinc-800 bg-zinc-900/40 px-3 py-2 text-xs text-zinc-400">
      <summary className="cursor-pointer text-zinc-300">Developer: generation debug</summary>
      <div className="mt-2 space-y-1">
        <div>Model: {model || "—"}</div>
        <div>Provider: {provider || "—"}</div>
        <div>Endpoint: native chat (/api/chat or /v1/chat/completions)</div>
        <div>Response depth: {generation.response_depth || "—"}</div>
        <div>Response mode: {generation.response_mode || "—"}</div>
        {generation.auto_detected_mode && <div>Auto-detected mode: {generation.auto_detected_mode}</div>}
        <div>Max output tokens: {(generation.generation_config as { max_output_tokens?: number })?.max_output_tokens ?? "—"}</div>
        <div>Temperature: {(generation.generation_config as { temperature?: number })?.temperature ?? "—"}</div>
        <div>Top p: {(generation.generation_config as { top_p?: number })?.top_p ?? "—"}</div>
        <div>Stop sequences: {JSON.stringify((generation.generation_config as { stop?: string[] })?.stop ?? [])}</div>
        <div>Finish reason: {generation.finish_reason || "—"}</div>
        <div>Raw finish: {generation.provider_raw_finish_reason || "—"}</div>
        <div>Output field: {generation.provider_output_field || "—"}</div>
        <div>Chars: {generation.char_count ?? "—"}</div>
        <div>Completion tokens: {generation.completion_tokens ?? "—"}</div>
        <div>Prompt tokens: {generation.prompt_tokens ?? "—"}</div>
        <div>Latency ms: {generation.latency_ms?.toFixed?.(0) ?? "—"}</div>
        <div>Short-answer retry: {generation.short_answer_retry ? "yes" : "no"}</div>
        <div>Two-pass: {generation.two_pass_used ? "yes" : "no"}</div>
        {generation.pipeline && (
          <div className="mt-2 border-t border-zinc-800 pt-2">
            <div className="text-zinc-300">Response pipeline</div>
            <div>Mode: {generation.pipeline.pipeline_mode || "—"}</div>
            <div>Stages: {(generation.pipeline.stages || []).join(" → ") || "—"}</div>
            <div>Revision passes: {generation.pipeline.passes ?? 0}</div>
            <div>Revised: {generation.pipeline.revised ? "yes" : "no"}</div>
            {generation.pipeline.quality && (
              <div>
                Quality gate: {generation.pipeline.quality.score ?? "—"}/10 ·{" "}
                {generation.pipeline.quality.passed ? "passed" : "failed"} (threshold{" "}
                {generation.pipeline.quality.threshold ?? "—"})
              </div>
            )}
            {generation.pipeline.quality?.problems?.length ? (
              <div className="text-amber-400">Problems: {generation.pipeline.quality.problems.join("; ")}</div>
            ) : null}
          </div>
        )}
        {generation.model_warnings?.map((w) => (
          <div key={w} className="text-amber-400">
            {w}
          </div>
        ))}
      </div>
    </details>
  );
}
