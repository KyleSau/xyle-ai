import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { NewsStoryCard } from "@/components/news/NewsStoryCard";
import { VideoEmbed } from "@/components/news/VideoEmbed";
import { fetchDigest } from "@/lib/news-api";

export default async function NewsDigestPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const { digest, stories } = await fetchDigest(slug);
  const featuredVideos = digest.metadata?.featured_videos ?? [];
  const [lead, ...rest] = stories;
  const dateline = digest.published_at_display || digest.date_display || "";

  return (
    <main className="mx-auto max-w-5xl px-4 py-8">
      <header className="border-b border-zinc-800 pb-5">
        <div className="flex flex-wrap items-center gap-2 text-[11px] uppercase tracking-[0.2em] text-zinc-500">
          <span className="font-semibold text-sky-400">Xyle News Desk</span>
          {digest.run_type && <span>· {digest.run_type} brief</span>}
        </div>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-zinc-50 sm:text-4xl">{digest.title}</h1>
        {dateline && <p className="mt-2 text-sm text-zinc-500">{dateline}</p>}
      </header>

      {lead && (
        <section className="mt-8">
          <NewsStoryCard story={lead} featured />
        </section>
      )}

      {rest.length > 0 && (
        <section className="mt-12">
          <h2 className="mb-4 border-l-2 border-sky-500/60 pl-3 text-sm font-semibold uppercase tracking-wide text-zinc-300">
            More stories
          </h2>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {rest.map((story) => (
              <NewsStoryCard key={story.id} story={story} />
            ))}
          </div>
        </section>
      )}

      {featuredVideos.length > 0 && (
        <section className="mt-12">
          <h2 className="mb-4 border-l-2 border-sky-500/60 pl-3 text-sm font-semibold uppercase tracking-wide text-zinc-300">
            Featured videos
          </h2>
          <div className="grid gap-4 sm:grid-cols-2">
            {featuredVideos.map((v) => (
              <VideoEmbed key={v.video_id} video={v} />
            ))}
          </div>
        </section>
      )}

      {digest.markdown && (
        <details className="group mt-12 rounded-2xl border border-zinc-800 bg-zinc-900/30 p-5">
          <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-semibold text-zinc-300 hover:text-zinc-100">
            <span>Full written brief</span>
            <span className="text-xs text-zinc-500 transition group-open:rotate-180">▾</span>
          </summary>
          <article className="prose-xyle mt-4 border-t border-zinc-800 pt-4">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{digest.markdown}</ReactMarkdown>
          </article>
        </details>
      )}

      {stories.length === 0 && !digest.markdown && (
        <p className="mt-8 text-sm text-zinc-500">No stories in this brief yet.</p>
      )}
    </main>
  );
}
