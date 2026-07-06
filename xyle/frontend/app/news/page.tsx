import Link from "next/link";
import { NewsDigestCard } from "@/components/news/NewsDigestCard";
import { NewsRunButton } from "@/components/news/NewsRunButton";
import { fetchDigests, fetchLatestDigest } from "@/lib/news-api";

const CATEGORIES = ["Top", "World", "U.S.", "Economy", "AI", "Technology", "War / Geopolitics", "Housing / Jobs", "Watchlist"];

export default async function NewsPage() {
  const [{ digest, message }, digests] = await Promise.all([fetchLatestDigest(), fetchDigests(12)]);

  return (
    <main className="mx-auto max-w-6xl px-4 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold text-zinc-100">Xyle News Desk</h1>
          <p className="mt-2 max-w-2xl text-sm text-zinc-400">
            AI-curated, evidence-based briefs with confidence labels. Social reaction is labeled as among analyzed posts — never proof.
          </p>
        </div>
        <NewsRunButton />
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        {CATEGORIES.map((cat) => (
          <span key={cat} className="rounded-full border border-zinc-800 px-3 py-1 text-xs text-zinc-400">
            {cat}
          </span>
        ))}
      </div>

      <section className="mt-8">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-zinc-200">Latest brief</h2>
          <Link href="/news/archive" className="text-sm text-sky-400 hover:underline">
            Archive
          </Link>
        </div>
        {digest ? (
          <NewsDigestCard digest={digest} />
        ) : (
          <div className="rounded-2xl border border-dashed border-zinc-800 p-8 text-sm text-zinc-500">
            {message || "No published brief yet. Run the news desk to generate one."}
          </div>
        )}
      </section>

      {digests.length > 1 && (
        <section className="mt-10">
          <h2 className="mb-4 text-lg font-semibold text-zinc-200">Recent digests</h2>
          <div className="grid gap-4 md:grid-cols-2">
            {digests.slice(0, 6).map((d) => (
              <NewsDigestCard key={d.id} digest={d} />
            ))}
          </div>
        </section>
      )}

      <div className="mt-8 flex gap-4 text-sm">
        <Link href="/news/sources" className="text-sky-400 hover:underline">
          Sources
        </Link>
      </div>
    </main>
  );
}
