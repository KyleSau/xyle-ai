import Link from "next/link";
import { fetchNewsSources } from "@/lib/news-api";

export default async function NewsSourcesPage() {
  const sources = await fetchNewsSources();
  return (
    <main className="mx-auto max-w-4xl px-4 py-8">
      <h1 className="text-2xl font-semibold text-zinc-100">News sources</h1>
      <p className="mt-2 text-sm text-zinc-400">Configured ingestion sources for the news desk.</p>
      <div className="mt-6 overflow-x-auto rounded-xl border border-zinc-800">
        <table className="min-w-full text-sm">
          <thead className="bg-zinc-900/80 text-left text-xs uppercase text-zinc-500">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3">Tier</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((s: { id: string; name: string; type: string; category: string; credibility_tier: number; enabled: boolean }) => (
              <tr key={s.id} className="border-t border-zinc-800">
                <td className="px-4 py-3 text-zinc-200">{s.name}</td>
                <td className="px-4 py-3 text-zinc-500">{s.type}</td>
                <td className="px-4 py-3 text-zinc-500">{s.category}</td>
                <td className="px-4 py-3 text-zinc-500">{s.credibility_tier}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Link href="/news" className="mt-8 inline-block text-sm text-sky-400 hover:underline">
        Back to news
      </Link>
    </main>
  );
}
