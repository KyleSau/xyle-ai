import type { NewsStory } from "@/lib/news-api";
import { ConfidenceBadge } from "@/components/shared/ConfidenceBadge";
import { RedditPulse } from "@/components/news/RedditPulse";
import { StoryImage } from "@/components/news/StoryImage";
import { StorySources } from "@/components/news/StorySources";
import { VideoEmbed } from "@/components/news/VideoEmbed";

type NewsStoryCardProps = {
  story: NewsStory;
  featured?: boolean;
};

export function NewsStoryCard({ story, featured = false }: NewsStoryCardProps) {
  const videos = story.videos ?? [];

  if (featured) {
    return (
      <article className="overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900/30">
        {story.image_url && (
          <StoryImage
            src={story.image_url}
            alt={story.title}
            className="h-64 w-full object-cover sm:h-80"
          />
        )}
        <div className="p-6">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-xs font-semibold uppercase tracking-[0.18em] text-sky-400">
              {story.category}
            </span>
            <ConfidenceBadge value={story.confidence} />
          </div>
          <h2 className="mt-3 text-2xl font-bold leading-tight text-zinc-50 sm:text-3xl">{story.title}</h2>
          {story.short_summary && (
            <p className="mt-3 text-base leading-relaxed text-zinc-300">{story.short_summary}</p>
          )}

          <StorySources sources={story.sources} />

          {videos.length > 0 && (
            <div className="mt-5">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
                Related video
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                {videos.slice(0, 2).map((v) => (
                  <VideoEmbed key={v.video_id} video={v} compact />
                ))}
              </div>
            </div>
          )}

          {story.reddit_pulse && story.reddit_pulse.length > 0 && <RedditPulse items={story.reddit_pulse} />}
        </div>
      </article>
    );
  }

  return (
    <article className="flex flex-col overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/30 transition hover:border-zinc-700">
      {story.image_url && (
        <StoryImage src={story.image_url} alt={story.title} className="h-40 w-full object-cover" />
      )}
      <div className="flex flex-1 flex-col p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-[0.15em] text-sky-400">
            {story.category}
          </span>
          <ConfidenceBadge value={story.confidence} />
        </div>
        <h3 className="mt-2 text-base font-semibold leading-snug text-zinc-100">{story.title}</h3>
        {story.short_summary && (
          <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-zinc-400">{story.short_summary}</p>
        )}
        <div className="mt-auto pt-4">
          <StorySources sources={story.sources} compact />
        </div>
      </div>
    </article>
  );
}
