import type { NewsSourceRef } from "@/lib/news-api";
import { StoryImage } from "@/components/news/StoryImage";

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

type StorySourcesProps = {
  sources: NewsSourceRef[];
  compact?: boolean;
};

/** Compact, newspaper-style attribution row: a small avatar + publisher per source. */
export function StorySources({ sources, compact = false }: StorySourcesProps) {
  if (!sources || sources.length === 0) return null;
  const shown = sources.slice(0, compact ? 3 : 5);
  return (
    <div className={compact ? "" : "mt-5"}>
      <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-zinc-500">Sources</div>
      <div className="flex flex-wrap gap-2">
        {shown.map((s) => {
          const label = s.publisher || hostOf(s.url);
          return (
            <a
              key={s.url}
              href={s.url}
              target="_blank"
              rel="noreferrer"
              title={s.title || label}
              className="inline-flex items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900/60 py-1 pl-1 pr-3 text-xs text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100"
            >
              {s.image_url ? (
                <StoryImage src={s.image_url} alt={label} className="h-5 w-5 rounded-full object-cover" />
              ) : (
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-zinc-800 text-[9px] font-semibold text-zinc-400">
                  {label.charAt(0).toUpperCase()}
                </span>
              )}
              <span className="max-w-[140px] truncate">{label}</span>
            </a>
          );
        })}
      </div>
    </div>
  );
}
