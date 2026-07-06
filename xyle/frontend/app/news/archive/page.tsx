import Link from "next/link";
import { NewsDigestCard } from "@/components/news/NewsDigestCard";
import { fetchDigests } from "@/lib/news-api";

export default async function NewsArchivePage() {
  const digests = await fetchDigests(50);
  return (
    <main className="mx-auto max-w-4xl px-4 py-8">
      <h1 className="text-2xl font-semibold text-zinc-100">News archive</h1>
      <p className="mt-2 text-sm text-zinc-400">Past AI-curated briefs.</p>
      <div className="mt-6 grid gap-4">
        {digests.map((d) => (
          <NewsDigestCard key={d.id} digest={d} />
        ))}
      </div>
      <Link href="/news" className="mt-8 inline-block text-sm text-sky-400 hover:underline">
        Back to news
      </Link>
    </main>
  );
}
