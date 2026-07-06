"use client";

import { ExternalLink } from "lucide-react";
import type { WebSearchMetadata } from "@/lib/types";

function domain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function WebSearchStatus({ webSearch }: { webSearch?: WebSearchMetadata }) {
  if (!webSearch?.used && !webSearch?.statusMessage) return null;
  return (
    <div className="mb-3 rounded-lg border border-emerald-900/40 bg-emerald-950/20 px-3 py-2 text-xs text-emerald-200">
      <div className="font-medium">{webSearch.statusMessage || "Searching web…"}</div>
      {webSearch.queries?.length ? (
        <div className="mt-1 text-emerald-300/80">Queries: {webSearch.queries.join(" · ")}</div>
      ) : null}
      {typeof webSearch.results_count === "number" ? (
        <div className="mt-1 text-emerald-300/80">
          Found {webSearch.results_count} sources · read {webSearch.pages_read ?? 0} pages
        </div>
      ) : null}
    </div>
  );
}

export function WebSourceCards({ webSearch }: { webSearch?: WebSearchMetadata }) {
  if (!webSearch?.sources?.length) return null;
  return (
    <div className="mt-4 space-y-2">
      <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">Sources</div>
      {webSearch.sources.map((source) => (
        <div key={source.id} className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-3">
          <div className="mb-1 flex items-start justify-between gap-2">
            <div>
              <div className="text-xs text-sky-400">[{source.id}] {domain(source.url)}</div>
              <div className="text-sm font-medium text-zinc-100">{source.title}</div>
            </div>
            <a
              href={source.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex shrink-0 items-center gap-1 text-xs text-zinc-400 hover:text-zinc-200"
            >
              Open <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>
          {source.snippet ? <p className="text-xs leading-relaxed text-zinc-400">{source.snippet}</p> : null}
        </div>
      ))}
      {webSearch.citations_used?.length ? (
        <div className="text-xs text-zinc-500">Citations used: {webSearch.citations_used.join(", ")}</div>
      ) : null}
    </div>
  );
}

export function WebSearchDebugPanel({ webSearch }: { webSearch?: WebSearchMetadata }) {
  if (!webSearch?.used) return null;
  return (
    <details className="mt-3 rounded-lg border border-zinc-800 bg-zinc-900/40 px-3 py-2 text-xs text-zinc-400">
      <summary className="cursor-pointer text-zinc-300">Developer: web search debug</summary>
      <div className="mt-2 space-y-1">
        <div>Provider: {webSearch.provider || "—"}</div>
        <div>Mode: {webSearch.mode || "—"}</div>
        <div>Queries: {JSON.stringify(webSearch.queries || [])}</div>
        <div>Results: {webSearch.results_count ?? webSearch.sources?.length ?? "—"}</div>
        <div>Pages fetched: {webSearch.pages_read ?? "—"}</div>
        <div>Fetch errors: {JSON.stringify(webSearch.fetch_errors || [])}</div>
        <div>Citations used: {JSON.stringify(webSearch.citations_used || [])}</div>
      </div>
    </details>
  );
}
