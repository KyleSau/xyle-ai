export function NoiseFilteredPanel({ items }: { items: string[] }) {
  if (!items.length) return null;
  return (
    <section className="rounded-2xl border border-zinc-800 bg-zinc-950/30 p-5">
      <h3 className="text-sm font-semibold uppercase tracking-wide text-zinc-400">Noise Filtered Out</h3>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-zinc-500">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}
