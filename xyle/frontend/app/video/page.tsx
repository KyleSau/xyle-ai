import Link from "next/link";
import { CrapMeter } from "@/components/video/CrapMeter";
import { fetchVideoFeed } from "@/lib/video-api";

const FILTERS = [
  { id: "newest", label: "Newest" },
  { id: "highest_crap", label: "Highest Crap" },
  { id: "lowest_crap", label: "Lowest Crap" },
];

export default async function VideoPage() {
  const items = await fetchVideoFeed({ sort: "newest", limit: 24 });

  return (
    <main className="mx-auto max-w-6xl px-4 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold text-zinc-100">Xyle Video Intelligence</h1>
          <p className="mt-2 max-w-2xl text-sm text-zinc-400">
            YouTube bullshit detector: claims, comment signals, and an explainable 💩 Crap Meter.
          </p>
        </div>
        <Link href="/video/analyze" className="rounded-lg bg-zinc-100 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-white">
          Analyze URL
        </Link>
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <Link
            key={f.id}
            href={`/video?sort=${f.id}`}
            className="rounded-full border border-zinc-800 px-3 py-1 text-xs text-zinc-400 hover:border-zinc-600"
          >
            {f.label}
          </Link>
        ))}
      </div>

      {items.length === 0 ? (
        <div className="mt-10 rounded-2xl border border-dashed border-zinc-800 p-8 text-sm text-zinc-500">
          No analyzed videos yet. Paste a YouTube URL on the analyze page to get started.
        </div>
      ) : (
        <div className="mt-8 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {items.map((item) => (
            <Link
              key={item.id}
              href={`/video/${item.youtube_video_id}`}
              className="rounded-2xl border border-zinc-800 bg-zinc-900/30 p-4 transition hover:border-zinc-700"
            >
              {item.thumbnail_url && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={item.thumbnail_url} alt="" className="mb-3 aspect-video w-full rounded-xl object-cover" />
              )}
              <h3 className="line-clamp-2 text-sm font-semibold text-zinc-100">{item.title}</h3>
              <p className="mt-1 text-xs text-zinc-500">{item.channel_name}</p>
              <div className="mt-3">
                <CrapMeter percentage={item.crap_meter.percentage} label={item.crap_meter.label} />
              </div>
            </Link>
          ))}
        </div>
      )}
    </main>
  );
}
