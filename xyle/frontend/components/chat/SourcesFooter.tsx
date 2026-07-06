"use client";

import { ChevronDown, Globe, Info } from "lucide-react";
import type { RetrievalMetadata, RetrievalValidSource, WebSearchMetadata } from "@/lib/types";
import { RetrievalDetails, hasAnyEvidence } from "@/components/chat/RetrievalPanel";

function domain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function collectValidSources(
  retrieval?: RetrievalMetadata,
  webSearch?: WebSearchMetadata,
): RetrievalValidSource[] {
  if (retrieval?.validSources?.length) return retrieval.validSources;
  // Legacy fallback: web search sources (already filtered server-side).
  if (webSearch?.sources?.length) {
    return webSearch.sources
      .filter((s) => s.url && !/example\.(org|com|net)/i.test(s.url))
      .map((s) => ({ url: s.url, title: s.title, domain: domain(s.url) }));
  }
  return [];
}

/**
 * Compact, answer-first source summary rendered AFTER the answer.
 * - Real sources: "Sources: fifa.com, espn.com" with an expandable detail view.
 * - No real sources: an honest "web search unavailable" line.
 * Large source cards are never shown before the answer.
 */
export function SourcesFooter({
  retrieval,
  webSearch,
  devMode = false,
}: {
  retrieval?: RetrievalMetadata;
  webSearch?: WebSearchMetadata;
  devMode?: boolean;
}) {
  const sources = collectValidSources(retrieval, webSearch);
  const searchUnavailable = Boolean(retrieval?.searchUnavailable ?? webSearch?.searchUnavailable);
  const mockActive = Boolean(retrieval?.mockActive ?? webSearch?.mockActive);
  const filesRead = retrieval?.evidence?.filesRead?.filter((f) => f.status === "read") ?? [];
  const hasDetails = hasAnyEvidence(retrieval) || retrieval?.gate?.problems?.length;

  // Nothing meaningful to show.
  if (!sources.length && !searchUnavailable && !filesRead.length && !hasDetails) return null;

  const domains = Array.from(new Set(sources.map((s) => s.domain || domain(s.url)))).filter(Boolean);
  const shown = domains.slice(0, 4);
  const extra = domains.length - shown.length;

  return (
    <div className="mt-3 border-t border-zinc-800/60 pt-2">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-zinc-500">
        {sources.length > 0 ? (
          <span className="inline-flex items-center gap-1.5">
            <Globe className="h-3.5 w-3.5" />
            <span className="text-zinc-400">Sources:</span>
            {shown.map((d, i) => (
              <span key={d}>
                <a
                  href={sources.find((s) => (s.domain || domain(s.url)) === d)?.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-sky-400/90 hover:underline"
                >
                  {d}
                </a>
                {i < shown.length - 1 ? "," : ""}
              </span>
            ))}
            {extra > 0 ? <span>+{extra} more</span> : null}
          </span>
        ) : searchUnavailable ? (
          <span className="inline-flex items-center gap-1.5 text-amber-400/90">
            <Info className="h-3.5 w-3.5" />
            Web search is unavailable — answered from model knowledge (may be outdated).
          </span>
        ) : filesRead.length > 0 ? (
          <span className="inline-flex items-center gap-1.5">
            <Globe className="h-3.5 w-3.5" />
            Read {filesRead.length} file{filesRead.length > 1 ? "s" : ""}
          </span>
        ) : null}

        {mockActive && devMode ? (
          <span className="rounded bg-amber-950/40 px-1.5 py-0.5 text-amber-300">
            mock provider (not real)
          </span>
        ) : null}
      </div>

      {hasDetails ? (
        <details className="group mt-1">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-[11px] text-zinc-500 hover:text-zinc-300">
            <ChevronDown className="h-3 w-3 transition-transform group-open:rotate-180" />
            Search details
          </summary>
          <div className="mt-2 rounded-xl border border-zinc-800 bg-zinc-900/40 p-3">
            <RetrievalDetails retrieval={retrieval} devMode={devMode} />
          </div>
        </details>
      ) : null}
    </div>
  );
}
