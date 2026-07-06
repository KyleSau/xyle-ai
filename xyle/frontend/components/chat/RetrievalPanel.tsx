"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileText,
  Globe,
  MonitorSmartphone,
  Search,
  XCircle,
} from "lucide-react";
import type { RetrievalMetadata } from "@/lib/types";

function domain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function hasAnyEvidence(retrieval?: RetrievalMetadata): boolean {
  const e = retrieval?.evidence;
  if (!e) return false;
  return Boolean(
    e.filesRead?.length ||
      e.urlsOpened?.length ||
      e.webSearchesRun?.length ||
      e.cachedSourcesUsed?.length ||
      e.browserAgentStatus?.length ||
      e.failedAccessAttempts?.length ||
      e.rejectedSources?.length,
  );
}

function Row({
  icon,
  children,
  tone = "default",
}: {
  icon: React.ReactNode;
  children: React.ReactNode;
  tone?: "default" | "warn" | "error" | "ok" | "muted";
}) {
  const toneClass = {
    default: "text-zinc-300",
    warn: "text-amber-300",
    error: "text-red-300",
    ok: "text-emerald-300",
    muted: "text-zinc-500",
  }[tone];
  return (
    <div className={`flex items-start gap-2 text-xs ${toneClass}`}>
      <span className="mt-0.5 shrink-0">{icon}</span>
      <span className="min-w-0 break-words">{children}</span>
    </div>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-600">{children}</div>;
}

/** Compact live status line shown while retrieval runs (tool activity only). */
export function RetrievalStatus({ retrieval }: { retrieval?: RetrievalMetadata }) {
  if (!retrieval?.statusMessage || hasAnyEvidence(retrieval)) return null;
  return (
    <div className="mb-2 flex items-center gap-2 text-xs text-zinc-400">
      <Search className="h-3.5 w-3.5 animate-pulse" /> {retrieval.statusMessage}
    </div>
  );
}

/** Full transparency body (no <details> wrapper). Real evidence + dev-only extras. */
export function RetrievalDetails({
  retrieval,
  devMode = false,
}: {
  retrieval?: RetrievalMetadata;
  devMode?: boolean;
}) {
  if (!retrieval) return null;
  const e = retrieval.evidence || {};
  const d = retrieval.decision;

  return (
    <div className="space-y-3">
      {retrieval.gate && !retrieval.gate.passed && retrieval.gate.problems?.length ? (
        <div className="rounded-lg border border-amber-900/50 bg-amber-950/20 p-2">
          <div className="mb-1 flex items-center gap-1.5 text-xs font-medium text-amber-300">
            <AlertTriangle className="h-3.5 w-3.5" /> Retrieval check
          </div>
          {retrieval.gate.problems.map((p, i) => (
            <Row key={i} icon={<AlertTriangle className="h-3.5 w-3.5" />} tone="warn">
              {p}
            </Row>
          ))}
        </div>
      ) : null}

      {devMode && retrieval.mockActive ? (
        <div className="rounded-lg border border-amber-900/50 bg-amber-950/20 px-2 py-1.5 text-xs text-amber-300">
          Mock search provider is active. Results are not real.
        </div>
      ) : null}

      {e.filesRead?.length ? (
        <div className="space-y-1">
          <SectionLabel>Files read</SectionLabel>
          {e.filesRead.map((f, i) => (
            <Row key={i} icon={<FileText className="h-3.5 w-3.5" />} tone={f.status === "read" ? "ok" : "error"}>
              {f.filename} <span className="text-zinc-500">({f.status})</span>
            </Row>
          ))}
        </div>
      ) : null}

      {e.urlsOpened?.length ? (
        <div className="space-y-1">
          <SectionLabel>URLs opened</SectionLabel>
          {e.urlsOpened.map((u, i) => (
            <Row
              key={i}
              icon={<ExternalLink className="h-3.5 w-3.5" />}
              tone={u.status === "opened" ? "ok" : u.status === "cached" ? "muted" : "error"}
            >
              <a href={u.url} target="_blank" rel="noreferrer" className="hover:underline">
                {u.title || domain(u.url)}
              </a>{" "}
              <span className="text-zinc-500">
                · {u.status}
                {u.fetchedAt ? ` · ${new Date(u.fetchedAt).toLocaleString()}` : ""}
                {u.error ? ` · ${u.error}` : ""}
              </span>
            </Row>
          ))}
        </div>
      ) : null}

      {e.cachedSourcesUsed?.length ? (
        <div className="space-y-1">
          <SectionLabel>Cached sources used</SectionLabel>
          {e.cachedSourcesUsed.map((c, i) => (
            <Row key={i} icon={<Clock className="h-3.5 w-3.5" />} tone={c.isStale ? "warn" : "muted"}>
              <a href={c.url} target="_blank" rel="noreferrer" className="hover:underline">
                {c.title || domain(c.url)}
              </a>{" "}
              <span className="text-zinc-500">
                {c.isStale ? "· STALE (ignored as current)" : "· cached"}
                {c.fetchedAt ? ` · fetched ${new Date(c.fetchedAt).toLocaleString()}` : ""}
              </span>
            </Row>
          ))}
        </div>
      ) : null}

      {e.browserAgentStatus?.length ? (
        <div className="space-y-1">
          <SectionLabel>Browser agent</SectionLabel>
          {e.browserAgentStatus.map((b, i) => (
            <Row key={i} icon={<MonitorSmartphone className="h-3.5 w-3.5" />} tone="warn">
              {domain(b.url)} · {b.status}
              {b.detail ? ` · ${b.detail}` : ""}
            </Row>
          ))}
        </div>
      ) : null}

      {e.failedAccessAttempts?.length ? (
        <div className="space-y-1">
          <SectionLabel>Access failures</SectionLabel>
          {e.failedAccessAttempts.map((f, i) => (
            <Row key={i} icon={<XCircle className="h-3.5 w-3.5" />} tone="error">
              {f.target} · {f.reason}
            </Row>
          ))}
        </div>
      ) : null}

      {/* Dev-only diagnostics: raw queries, rejected sources, fetch errors. */}
      {devMode && e.webSearchesRun?.length ? (
        <div className="space-y-1">
          <SectionLabel>Raw search queries (dev)</SectionLabel>
          {e.webSearchesRun.map((s, i) => (
            <Row key={i} icon={<Search className="h-3.5 w-3.5" />} tone="muted">
              <span className="font-mono">{s.query}</span> <span className="text-zinc-500">· {s.provider} · {s.results_count} results</span>
            </Row>
          ))}
        </div>
      ) : null}

      {devMode && e.rejectedSources?.length ? (
        <div className="space-y-1">
          <SectionLabel>Rejected sources (dev)</SectionLabel>
          {e.rejectedSources.map((r, i) => (
            <Row key={i} icon={<XCircle className="h-3.5 w-3.5" />} tone="muted">
              {domain(r.url) || r.url} · {r.reason}
              {r.isMock ? " · mock" : ""}
            </Row>
          ))}
        </div>
      ) : null}

      {retrieval.gate?.passed && hasAnyEvidence(retrieval) ? (
        <Row icon={<CheckCircle2 className="h-3.5 w-3.5" />} tone="ok">
          Retrieval honesty check passed
        </Row>
      ) : null}

      {d?.reason ? <div className="pt-1 text-[11px] text-zinc-600">Why: {d.reason}</div> : null}
    </div>
  );
}

/** Standalone collapsible panel (kept for compatibility / Deep Research mode). */
export function RetrievalPanel({
  retrieval,
  devMode = false,
  defaultOpen = false,
}: {
  retrieval?: RetrievalMetadata;
  devMode?: boolean;
  defaultOpen?: boolean;
}) {
  if (!retrieval || (!hasAnyEvidence(retrieval) && !retrieval.gate?.problems?.length)) return null;
  return (
    <details className="mt-4 rounded-xl border border-zinc-800 bg-zinc-900/40 p-3" open={defaultOpen}>
      <summary className="flex cursor-pointer items-center gap-2 text-xs font-medium uppercase tracking-wide text-zinc-400">
        <Globe className="h-3.5 w-3.5" /> Retrieval
      </summary>
      <div className="mt-3">
        <RetrievalDetails retrieval={retrieval} devMode={devMode} />
      </div>
    </details>
  );
}
