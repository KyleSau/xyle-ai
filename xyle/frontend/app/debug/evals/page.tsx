"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  fetchEvalRun,
  fetchEvalRuns,
  runQualityEvals,
  type EvalRun,
  type EvalResultRow,
} from "@/lib/debug-api";

export default function DebugEvalsPage() {
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [selected, setSelected] = useState<EvalRun | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openOutput, setOpenOutput] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    try {
      const list = await fetchEvalRuns(25);
      setRuns(list);
      if (list[0]) {
        const full = await fetchEvalRun(list[0].id);
        setSelected(full);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load runs");
    }
  }, []);

  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  async function handleRun() {
    setRunning(true);
    setError(null);
    try {
      const run = await runQualityEvals({ run_baseline: true, run_experiment: true });
      setSelected(run);
      await loadRuns();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Eval run failed");
    } finally {
      setRunning(false);
    }
  }

  async function selectRun(id: string) {
    try {
      setSelected(await fetchEvalRun(id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load run");
    }
  }

  const summary = selected?.summary;

  return (
    <main className="mx-auto max-w-6xl px-4 py-8">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-zinc-100">Response-Quality Evals</h1>
          <p className="mt-1 text-sm text-zinc-400">Baseline (one-shot) vs experiment (response pipeline).</p>
        </div>
        <div className="flex gap-2">
          <Link href="/debug/llm" className="rounded-lg border border-zinc-800 px-3 py-1.5 text-sm text-zinc-300 hover:bg-zinc-900">
            ← LLM
          </Link>
          <button
            onClick={handleRun}
            disabled={running}
            className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {running ? "Running… (this can take a while)" : "Run eval suite"}
          </button>
        </div>
      </div>

      {error && <div className="mt-6 rounded-lg border border-red-900 bg-red-950/40 p-4 text-sm text-red-300">{error}</div>}

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[220px_1fr]">
        <aside>
          <h2 className="mb-2 text-xs font-semibold uppercase text-zinc-500">Runs</h2>
          <div className="space-y-1">
            {runs.length === 0 && <div className="text-sm text-zinc-500">No runs yet.</div>}
            {runs.map((r) => (
              <button
                key={r.id}
                onClick={() => selectRun(r.id)}
                className={`block w-full rounded-lg px-3 py-2 text-left text-xs ${
                  selected?.id === r.id ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:bg-zinc-900"
                }`}
              >
                <div className="font-medium">{r.id}</div>
                <div className="text-zinc-500">
                  {r.summary?.improvement >= 0 ? "+" : ""}
                  {r.summary?.improvement} judge · {r.regression?.passed ? "pass" : "fail"}
                </div>
              </button>
            ))}
          </div>
        </aside>

        <section>
          {!selected && <div className="text-sm text-zinc-500">Select or run an eval.</div>}
          {selected && summary && (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Stat label="Baseline judge" value={summary.baseline_avg_judge_score.toFixed(1)} />
                <Stat
                  label="Experiment judge"
                  value={summary.experiment_avg_judge_score.toFixed(1)}
                  tone={summary.improvement > 0 ? "good" : summary.improvement < 0 ? "bad" : undefined}
                />
                <Stat
                  label="Improvement"
                  value={`${summary.improvement >= 0 ? "+" : ""}${summary.improvement}`}
                  tone={summary.improvement >= 1 ? "good" : summary.improvement < 0 ? "bad" : undefined}
                />
                <Stat label="Latency +" value={`${Math.round(summary.latency_increase_ms)}ms`} />
                <Stat label="Baseline pass" value={`${Math.round(summary.baseline_pass_rate * 100)}%`} />
                <Stat
                  label="Experiment pass"
                  value={`${Math.round(summary.experiment_pass_rate * 100)}%`}
                  tone={summary.experiment_pass_rate >= 0.8 ? "good" : undefined}
                />
                <Stat
                  label="Regression gate"
                  value={selected.regression?.passed ? "PASS" : "FAIL"}
                  tone={selected.regression?.passed ? "good" : "bad"}
                />
                <Stat label="Prompts" value={String(selected.total_prompts)} />
              </div>

              {selected.regression?.reasons?.length ? (
                <div className="mt-4 rounded-lg border border-amber-900 bg-amber-950/30 p-3 text-xs text-amber-300">
                  {selected.regression.reasons.map((r) => (
                    <div key={r}>⚠ {r}</div>
                  ))}
                </div>
              ) : null}

              <div className="mt-6 overflow-hidden rounded-lg border border-zinc-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-900/60 text-zinc-400">
                    <tr>
                      <th className="px-3 py-2">Prompt</th>
                      <th className="px-3 py-2">Base judge</th>
                      <th className="px-3 py-2">Exp judge</th>
                      <th className="px-3 py-2">Δ</th>
                      <th className="px-3 py-2">Base chars</th>
                      <th className="px-3 py-2">Exp chars</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2"></th>
                    </tr>
                  </thead>
                  <tbody className="text-zinc-300">
                    {(selected.experiment || []).map((exp) => {
                      const base = (selected.baseline || []).find((b) => b.eval_prompt_id === exp.eval_prompt_id);
                      const delta = base ? Math.round((exp.judge_score - base.judge_score) * 10) / 10 : 0;
                      const indicator = delta > 0 ? "improved" : delta < -1 ? "regressed" : "unchanged";
                      return (
                        <tr key={exp.eval_prompt_id} className="border-t border-zinc-800 align-top">
                          <td className="px-3 py-2 font-medium text-zinc-100">{exp.eval_prompt_id}</td>
                          <td className="px-3 py-2">{base?.judge_score ?? "—"}</td>
                          <td className="px-3 py-2">{exp.judge_score}</td>
                          <td className={`px-3 py-2 ${delta > 0 ? "text-emerald-400" : delta < 0 ? "text-red-400" : "text-zinc-500"}`}>
                            {delta >= 0 ? "+" : ""}
                            {delta}
                          </td>
                          <td className="px-3 py-2">{base?.char_count ?? "—"}</td>
                          <td className="px-3 py-2">{exp.char_count}</td>
                          <td className="px-3 py-2">
                            <Badge kind={exp.passed ? indicator : "failed"} />
                          </td>
                          <td className="px-3 py-2">
                            <button
                              onClick={() => setOpenOutput(openOutput === exp.eval_prompt_id ? null : exp.eval_prompt_id)}
                              className="text-sky-400 hover:underline"
                            >
                              {openOutput === exp.eval_prompt_id ? "Hide" : "Open"}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {openOutput && (
                <OutputDiff
                  baseline={(selected.baseline || []).find((b) => b.eval_prompt_id === openOutput)}
                  experiment={(selected.experiment || []).find((e) => e.eval_prompt_id === openOutput)}
                />
              )}
            </>
          )}
        </section>
      </div>
    </main>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "good" | "bad" }) {
  const color = tone === "good" ? "text-emerald-400" : tone === "bad" ? "text-red-400" : "text-zinc-100";
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/40 px-3 py-2">
      <div className="text-xs text-zinc-500">{label}</div>
      <div className={`text-lg font-semibold ${color}`}>{value}</div>
    </div>
  );
}

function Badge({ kind }: { kind: string }) {
  const map: Record<string, string> = {
    improved: "bg-emerald-500/20 text-emerald-300",
    regressed: "bg-red-500/20 text-red-300",
    unchanged: "bg-zinc-700/40 text-zinc-300",
    failed: "bg-amber-500/20 text-amber-300",
  };
  return <span className={`rounded-full px-2 py-0.5 text-[11px] ${map[kind] || map.unchanged}`}>{kind}</span>;
}

function OutputDiff({ baseline, experiment }: { baseline?: EvalResultRow; experiment?: EvalResultRow }) {
  return (
    <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
      <div>
        <h3 className="mb-1 text-xs font-semibold text-zinc-400">Baseline ({baseline?.char_count ?? 0} chars)</h3>
        <pre className="max-h-96 overflow-auto rounded-lg border border-zinc-800 bg-zinc-900/40 p-3 text-xs text-zinc-300 whitespace-pre-wrap">
          {baseline?.output_text || "—"}
        </pre>
      </div>
      <div>
        <h3 className="mb-1 text-xs font-semibold text-zinc-400">Experiment ({experiment?.char_count ?? 0} chars)</h3>
        <pre className="max-h-96 overflow-auto rounded-lg border border-emerald-900/60 bg-emerald-950/10 p-3 text-xs text-zinc-200 whitespace-pre-wrap">
          {experiment?.output_text || "—"}
        </pre>
      </div>
    </div>
  );
}
