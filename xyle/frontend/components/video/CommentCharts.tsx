type ChartProps = { data: Record<string, number>; title: string };

function BarChart({ data, title }: ChartProps) {
  const entries = Object.entries(data);
  const max = Math.max(...entries.map(([, v]) => v), 1);
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/30 p-4">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{title}</h4>
      <div className="mt-3 space-y-2">
        {entries.map(([key, value]) => (
          <div key={key}>
            <div className="mb-1 flex justify-between text-xs text-zinc-400">
              <span>{key}</span>
              <span>{value}</span>
            </div>
            <div className="h-2 rounded-full bg-zinc-800">
              <div className="h-2 rounded-full bg-sky-500" style={{ width: `${(value / max) * 100}%` }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function CommentSentimentChart({ data }: { data: Record<string, number> }) {
  return <BarChart data={data} title="Sentiment (analyzed comments)" />;
}

export function CommentStancePie({ data }: { data: Record<string, number> }) {
  return <BarChart data={data} title="Stance toward video" />;
}

export function CommentTopicBars({ data }: { data: Array<{ topic: string; count: number }> }) {
  const mapped = Object.fromEntries(data.map((d) => [d.topic, d.count]));
  return <BarChart data={mapped} title="Top topics" />;
}

export function EntityStanceChart({ data }: { data: Record<string, number> }) {
  return <BarChart data={data} title="Entity stance" />;
}
