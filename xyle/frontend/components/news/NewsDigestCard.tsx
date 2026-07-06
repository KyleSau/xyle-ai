import Link from "next/link";
import type { NewsDigestSummary } from "@/lib/news-api";
import { ConfidenceBadge } from "@/components/shared/ConfidenceBadge";
import { StoryImage } from "@/components/news/StoryImage";
import { formatDigestWhen } from "@/lib/format-datetime";

export function NewsDigestCard({ digest }: { digest: NewsDigestSummary }) {
  const hero = digest.metadata?.hero_image_url;
  const storyCount = digest.metadata?.story_count;
  return (
    <Link
      href={`/news/${digest.slug}`}
      className="block overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900/40 transition hover:border-zinc-700"
    >
      {hero && <StoryImage src={hero} alt={digest.title} className="h-40 w-full object-cover" />}
      <div className="p-5">
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-lg font-semibold text-zinc-100">{digest.title}</h3>
          <span className="text-xs uppercase tracking-wide text-zinc-500">{digest.run_type}</span>
        </div>
        <p className="mt-2 text-sm text-zinc-400">{formatDigestWhen(digest)}</p>
        <div className="mt-3 flex items-center gap-2">
          <ConfidenceBadge value="partially_confirmed" />
          {typeof storyCount === "number" && (
            <span className="text-xs text-zinc-500">{storyCount} stories</span>
          )}
        </div>
      </div>
    </Link>
  );
}
