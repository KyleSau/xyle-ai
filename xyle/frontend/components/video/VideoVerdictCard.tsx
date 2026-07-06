export function VideoVerdictCard({ recommendation, summary }: { recommendation: string; summary?: string }) {
  return (
    <div className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-5">
      <p className="text-xs uppercase tracking-wide text-zinc-500">Final verdict</p>
      <p className="mt-2 text-xl font-semibold capitalize text-zinc-100">{recommendation.replace(/_/g, " ")}</p>
      {summary && <p className="mt-3 text-sm leading-relaxed text-zinc-400">{summary}</p>}
    </div>
  );
}
