import { API_URL } from "@/lib/chat-api";

export type LlmDiagnostics = {
  provider: string;
  model: string;
  endpoint: string;
  output_token_field: string;
  chat_format: string;
  max_output_tokens: number;
  default_reasoning_effort: string;
  response_pipeline_enabled: boolean;
  model_warnings: string[];
  system_prompt: string;
  pipeline_modes: Record<string, Record<string, unknown>>;
  depth_to_max_tokens: Record<string, number>;
  eval_thresholds: { max_latency_ms: number; min_avg_improvement: number; min_pass_rate: number };
};

export type EvalResultRow = {
  eval_prompt_id: string;
  category?: string;
  config: string;
  output_text: string;
  char_count: number;
  word_count: number;
  latency_ms: number;
  finish_reason?: string;
  deterministic_score: number;
  deterministic_passed: boolean;
  failure_reasons: string[];
  judge_score: number;
  judge_json: Record<string, unknown>;
  passed: boolean;
  pipeline?: Record<string, unknown>;
};

export type EvalSummary = {
  baseline_avg_judge_score: number;
  experiment_avg_judge_score: number;
  improvement: number;
  baseline_pass_rate: number;
  experiment_pass_rate: number;
  baseline_avg_latency_ms: number;
  experiment_avg_latency_ms: number;
  latency_increase_ms: number;
  biggest_improvements: { id: string; judge_delta: number; baseline_judge: number; experiment_judge: number }[];
  regressions: { id: string; judge_delta: number; baseline_judge: number; experiment_judge: number }[];
  deltas: { id: string; judge_delta: number; char_delta: number; baseline_judge: number; experiment_judge: number }[];
};

export type EvalRun = {
  id: string;
  created_at: string;
  model: string;
  provider: string;
  judge_model?: string;
  notes?: string;
  total_prompts: number;
  summary: EvalSummary;
  regression: { passed: boolean; reasons: string[] };
  baseline?: EvalResultRow[];
  experiment?: EvalResultRow[];
  human_ratings?: Record<string, unknown>;
};

export async function fetchLlmDiagnostics(): Promise<LlmDiagnostics> {
  const res = await fetch(`${API_URL}/api/llm/diagnostics`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Diagnostics failed (${res.status})`);
  return res.json();
}

export async function fetchEvalRuns(limit = 25): Promise<EvalRun[]> {
  const res = await fetch(`${API_URL}/api/evals/quality/runs?limit=${limit}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Eval runs failed (${res.status})`);
  const data = await res.json();
  return data.runs ?? [];
}

export async function fetchEvalRun(runId: string): Promise<EvalRun> {
  const res = await fetch(`${API_URL}/api/evals/quality/runs/${runId}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Eval run failed (${res.status})`);
  return res.json();
}

export async function runQualityEvals(body: {
  prompt_ids?: string[];
  run_baseline?: boolean;
  run_experiment?: boolean;
  judge_model?: string;
  notes?: string;
}): Promise<EvalRun> {
  const res = await fetch(`${API_URL}/api/evals/quality/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(text || `Eval run failed (${res.status})`);
  }
  return res.json();
}
