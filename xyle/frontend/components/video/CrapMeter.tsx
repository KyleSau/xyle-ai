type CrapMeterProps = {
  percentage: number;
  label: string;
  breakdown?: Record<string, number>;
};

export function CrapMeter({ percentage, label, breakdown }: CrapMeterProps) {
  return (
    <div className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-5">
      <div className="flex items-end gap-3">
        <span className="text-4xl">💩</span>
        <div>
          <div className="text-3xl font-bold text-zinc-100">{percentage}%</div>
          <div className="text-sm text-zinc-400">{label}</div>
        </div>
      </div>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-zinc-800">
        <div className="h-full rounded-full bg-amber-500" style={{ width: `${percentage}%` }} />
      </div>
      {breakdown && (
        <dl className="mt-4 grid grid-cols-2 gap-2 text-xs text-zinc-400">
          {Object.entries(breakdown).map(([key, value]) => (
            <div key={key} className="flex justify-between gap-2 rounded-lg bg-zinc-950/50 px-2 py-1">
              <dt>{key.replace(/_/g, " ")}</dt>
              <dd>{typeof value === "number" ? value.toFixed(2) : value}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
