"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchLlmDiagnostics, type LlmDiagnostics } from "@/lib/debug-api";

export default function DebugLlmPage() {
  const [data, setData] = useState<LlmDiagnostics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    fetchLlmDiagnostics()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  async function copyDiagnostic() {
    if (!data) return;
    await navigator.clipboard.writeText(JSON.stringify(data, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-8">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-zinc-100">LLM Diagnostics</h1>
          <p className="mt-1 text-sm text-zinc-400">Provider, model, chat format, pipeline modes, and token mapping.</p>
        </div>
        <div className="flex gap-2">
          <Link href="/debug/evals" className="rounded-lg border border-zinc-800 px-3 py-1.5 text-sm text-zinc-300 hover:bg-zinc-900">
            Evals →
          </Link>
          <button
            onClick={copyDiagnostic}
            disabled={!data}
            className="rounded-lg bg-sky-600 px-3 py-1.5 text-sm text-white hover:bg-sky-500 disabled:opacity-50"
          >
            {copied ? "Copied" : "Copy Diagnostic JSON"}
          </button>
        </div>
      </div>

      {error && <div className="mt-6 rounded-lg border border-red-900 bg-red-950/40 p-4 text-sm text-red-300">{error}</div>}
      {!data && !error && <div className="mt-6 text-sm text-zinc-500">Loading…</div>}

      {data && (
        <div className="mt-6 space-y-6">
          <section className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label="Provider" value={data.provider} />
            <Field label="Model" value={data.model} />
            <Field label="Endpoint" value={data.endpoint || "—"} />
            <Field label="Chat format" value={data.chat_format} />
            <Field label="Output token field" value={data.output_token_field} />
            <Field label="Max output tokens" value={String(data.max_output_tokens)} />
            <Field label="Default reasoning effort" value={data.default_reasoning_effort} />
            <Field label="Pipeline enabled" value={data.response_pipeline_enabled ? "yes" : "no"} />
          </section>

          {data.model_warnings.length > 0 && (
            <section className="rounded-lg border border-amber-900 bg-amber-950/30 p-4 text-sm text-amber-300">
              {data.model_warnings.map((w) => (
                <div key={w}>⚠ {w}</div>
              ))}
            </section>
          )}

          <section>
            <h2 className="mb-2 text-sm font-semibold text-zinc-200">Depth → max tokens</h2>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {Object.entries(data.depth_to_max_tokens).map(([k, v]) => (
                <div key={k} className="rounded-lg border border-zinc-800 bg-zinc-900/40 px-3 py-2 text-sm">
                  <div className="text-zinc-400">{k}</div>
                  <div className="text-zinc-100">{v}</div>
                </div>
              ))}
            </div>
          </section>

          <section>
            <h2 className="mb-2 text-sm font-semibold text-zinc-200">Pipeline modes</h2>
            <div className="overflow-hidden rounded-lg border border-zinc-800">
              <table className="w-full text-left text-xs">
                <thead className="bg-zinc-900/60 text-zinc-400">
                  <tr>
                    <th className="px-3 py-2">Mode</th>
                    <th className="px-3 py-2">Planning</th>
                    <th className="px-3 py-2">Critique</th>
                    <th className="px-3 py-2">Revision</th>
                    <th className="px-3 py-2">Gate</th>
                    <th className="px-3 py-2">Passes</th>
                  </tr>
                </thead>
                <tbody className="text-zinc-300">
                  {Object.entries(data.pipeline_modes).map(([mode, s]) => {
                    const cfg = s as Record<string, unknown>;
                    return (
                      <tr key={mode} className="border-t border-zinc-800">
                        <td className="px-3 py-2 font-medium text-zinc-100">{mode}</td>
                        <td className="px-3 py-2">{cfg.enable_private_planning ? "✓" : "—"}</td>
                        <td className="px-3 py-2">{cfg.enable_self_critique ? "✓" : "—"}</td>
                        <td className="px-3 py-2">{cfg.enable_revision_pass ? "✓" : "—"}</td>
                        <td className="px-3 py-2">{cfg.enable_quality_gate ? "✓" : "—"}</td>
                        <td className="px-3 py-2">{String(cfg.max_reasoning_passes ?? 0)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section>
            <h2 className="mb-2 text-sm font-semibold text-zinc-200">Base system prompt</h2>
            <pre className="max-h-72 overflow-auto rounded-lg border border-zinc-800 bg-zinc-900/40 p-3 text-xs text-zinc-300 whitespace-pre-wrap">
              {data.system_prompt}
            </pre>
          </section>
        </div>
      )}
    </main>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/40 px-3 py-2">
      <div className="text-xs text-zinc-500">{label}</div>
      <div className="text-sm text-zinc-100 break-words">{value}</div>
    </div>
  );
}
