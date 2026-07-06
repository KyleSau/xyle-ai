"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import {
  cancelResearch,
  defaultResearchRequest,
  getResearchReport,
  getResearchSources,
  pollResearchJob,
  startResearch,
} from "@/lib/research-api";
import type { ResearchDepth, ResearchEvent, ResearchPlan, ResearchReport, ResearchStatus } from "@/lib/research-types";
import { copyToClipboard } from "@/lib/utils";
import { Check, Copy, Download, Loader2, X } from "lucide-react";

type DeepResearchModalProps = {
  open: boolean;
  onClose: () => void;
  devMode?: boolean;
  conversationId?: string;
  onReportReady?: (query: string, markdown: string) => void;
};

const DEPTHS: { id: ResearchDepth; label: string; hint: string }[] = [
  { id: "quick", label: "Quick", hint: "1 round · up to 5 sources" },
  { id: "standard", label: "Standard", hint: "2 rounds · up to 15 sources" },
  { id: "deep", label: "Deep", hint: "3 rounds · up to 30 sources" },
  { id: "exhaustive", label: "Exhaustive", hint: "5 rounds · up to 60 sources" },
];

export function DeepResearchModal({
  open,
  onClose,
  devMode,
  conversationId,
  onReportReady,
}: DeepResearchModalProps) {
  const [query, setQuery] = useState("");
  const [depth, setDepth] = useState<ResearchDepth>("standard");
  const [webEnabled, setWebEnabled] = useState(true);
  const [localRag, setLocalRag] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState<ResearchStatus | null>(null);
  const [events, setEvents] = useState<ResearchEvent[]>([]);
  const [report, setReport] = useState<ResearchReport | null>(null);
  const [sourcesCount, setSourcesCount] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const stopPollRef = useRef<(() => void) | null>(null);

  const running = Boolean(
    jobId && status && !["complete", "failed", "cancelled"].includes(status.status),
  );

  const reset = useCallback(() => {
    stopPollRef.current?.();
    stopPollRef.current = null;
    setJobId(null);
    setStatus(null);
    setEvents([]);
    setReport(null);
    setSourcesCount(0);
    setError(null);
  }, []);

  useEffect(() => {
    if (!open) reset();
  }, [open, reset]);

  useEffect(() => {
    return () => stopPollRef.current?.();
  }, []);

  const plan: ResearchPlan | null | undefined = status?.plan;

  async function handleStart() {
    const trimmed = query.trim();
    if (!trimmed || running) return;
    reset();
    setError(null);
    try {
      const req = defaultResearchRequest(trimmed, depth);
      req.sources.web = webEnabled;
      req.sources.localRag = localRag;
      if (conversationId) req.conversation_id = conversationId;
      const { jobId: id } = await startResearch(req);
      setJobId(id);
      stopPollRef.current = pollResearchJob(
        id,
        {
          onStatus: (s) => setStatus(s),
          onEvents: (incoming) => setEvents((prev) => [...prev, ...incoming]),
          onComplete: async (s) => {
            setStatus(s);
            if (s.status === "complete") {
              try {
                const [rep, src] = await Promise.all([getResearchReport(id), getResearchSources(id)]);
                setReport(rep);
                setSourcesCount(src.sources.length);
                onReportReady?.(trimmed, rep.markdown);
              } catch (err) {
                setError(err instanceof Error ? err.message : "Failed to load report");
              }
            } else if (s.error_message) {
              setError(s.error_message);
            }
          },
          onError: (err) => setError(err.message),
        },
        1800,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start research");
    }
  }

  async function handleCancel() {
    if (!jobId) return;
    try {
      await cancelResearch(jobId);
    } catch {
      /* ignore */
    }
    stopPollRef.current?.();
  }

  async function handleCopy() {
    if (!report?.markdown) return;
    const ok = await copyToClipboard(report.markdown);
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    }
  }

  function handleExport() {
    if (!report?.markdown) return;
    const blob = new Blob([report.markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `xyle-research-${jobId || "report"}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const statusLabel = useMemo(() => {
    if (!status) return "Ready";
    return status.status.replace(/_/g, " ");
  }, [status]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 p-2 sm:items-center sm:p-4">
      <div className="flex h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-zinc-800 bg-[#171717] shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-3">
          <div>
            <h2 className="text-base font-medium text-zinc-100">Deep Research</h2>
            <p className="text-xs text-zinc-500">Plan → search → read → extract notes → verify → cited report</p>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[1fr_320px]">
          <div className="min-h-0 overflow-y-auto border-b border-zinc-800 p-4 lg:border-b-0 lg:border-r">
            {!report ? (
              <div className="space-y-4">
                <Textarea
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="What should Xyle research in depth?"
                  rows={4}
                  disabled={running}
                />

                <div>
                  <div className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-500">Depth</div>
                  <div className="flex flex-wrap gap-2">
                    {DEPTHS.map((d) => (
                      <button
                        key={d.id}
                        type="button"
                        disabled={running}
                        onClick={() => setDepth(d.id)}
                        className={`rounded-xl border px-3 py-2 text-left text-xs ${
                          depth === d.id
                            ? "border-sky-500/50 bg-sky-500/10 text-sky-200"
                            : "border-zinc-700 text-zinc-300 hover:bg-zinc-800/60"
                        }`}
                      >
                        <div className="font-medium">{d.label}</div>
                        <div className="text-zinc-500">{d.hint}</div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-2 rounded-xl border border-zinc-800 p-3">
                  <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">Sources</div>
                  <label className="flex items-center justify-between text-sm text-zinc-300">
                    Web
                    <Switch checked={webEnabled} onCheckedChange={setWebEnabled} disabled={running} />
                  </label>
                  <label className="flex items-center justify-between text-sm text-zinc-300">
                    Local knowledge base (RAG)
                    <Switch checked={localRag} onCheckedChange={setLocalRag} disabled={running || !webEnabled} />
                  </label>
                  <p className="text-xs text-zinc-500">Uploaded files and connectors coming next.</p>
                </div>

                {plan && (
                  <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-3 text-sm">
                    <div className="mb-2 font-medium text-zinc-200">Research plan</div>
                    <div className="text-zinc-400">{plan.objective}</div>
                    {plan.subquestions?.length ? (
                      <ul className="mt-2 list-disc pl-5 text-zinc-400">
                        {plan.subquestions.slice(0, 6).map((q) => (
                          <li key={q}>{q}</li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                )}

                {error && <div className="rounded-lg border border-red-900/50 bg-red-950/30 p-3 text-sm text-red-300">{error}</div>}

                <div className="flex gap-2">
                  {!running ? (
                    <Button onClick={() => void handleStart()} disabled={!query.trim()}>
                      Start research
                    </Button>
                  ) : (
                    <Button variant="secondary" onClick={() => void handleCancel()}>
                      Cancel
                    </Button>
                  )}
                </div>
              </div>
            ) : (
              <div>
                <div className="mb-3 flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" onClick={() => void handleCopy()}>
                    {copied ? <Check className="mr-1 h-3.5 w-3.5" /> : <Copy className="mr-1 h-3.5 w-3.5" />}
                    Copy markdown
                  </Button>
                  <Button size="sm" variant="secondary" onClick={handleExport}>
                    <Download className="mr-1 h-3.5 w-3.5" />
                    Export markdown
                  </Button>
                  <Button size="sm" variant="ghost" onClick={reset}>
                    New research
                  </Button>
                </div>
                <div className="prose-xyle rounded-xl border border-zinc-800 bg-zinc-950/40 p-4">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{report.markdown}</ReactMarkdown>
                </div>
              </div>
            )}
          </div>

          <div className="flex min-h-0 flex-col">
            <div className="border-b border-zinc-800 px-4 py-3">
              <div className="flex items-center gap-2 text-sm text-zinc-300">
                {running && <Loader2 className="h-4 w-4 animate-spin text-sky-400" />}
                <span className="capitalize">{statusLabel}</span>
              </div>
              {jobId && <div className="mt-1 truncate text-xs text-zinc-500">Job {jobId}</div>}
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto p-3">
              <div className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-500">Activity</div>
              <div className="space-y-2">
                {events.length === 0 && !running && (
                  <p className="text-sm text-zinc-500">Activity will appear here while research runs.</p>
                )}
                {events.map((event) => (
                  <div key={event.id} className="rounded-lg border border-zinc-800 bg-zinc-900/30 px-3 py-2 text-xs">
                    <div className="text-zinc-500">{new Date(event.timestamp).toLocaleTimeString()}</div>
                    <div className="text-zinc-200">{event.message}</div>
                  </div>
                ))}
              </div>
            </div>

            {devMode && status && (
              <div className="border-t border-zinc-800 p-3 text-xs text-zinc-400">
                <div className="mb-1 font-medium text-zinc-300">Developer debug</div>
                <div>Depth: {status.depth}</div>
                <div>Rounds: {String(status.stats?.rounds_completed ?? "—")}</div>
                <div>Queries: {String(status.stats?.queries_run ?? "—")}</div>
                <div>Sources read: {String(status.stats?.sources_read ?? sourcesCount)}</div>
                <div>Notes: {String(status.stats?.notes_extracted ?? "—")}</div>
                <div>Cited: {String(status.stats?.sources_cited ?? "—")}</div>
                <div>Elapsed ms: {String(status.stats?.elapsed_ms ?? "—")}</div>
                <div>Search provider: {String(status.stats?.search_provider ?? "—")}</div>
                <div>Errors skipped: {String(status.stats?.errors_skipped ?? "—")}</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
