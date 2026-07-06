const LABELS: Record<string, string> = {
  confirmed: "Confirmed",
  likely_true: "Likely true",
  partially_confirmed: "Partially confirmed",
  disputed: "Disputed",
  single_source_unverified: "Single-source / unverified",
  misleading: "Misleading",
  false: "False",
  verified: "Verified",
  false_or_misleading: "False / misleading",
  opinion_not_fact_checkable: "Opinion",
};

const COLORS: Record<string, string> = {
  confirmed: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  likely_true: "bg-green-500/15 text-green-300 border-green-500/30",
  partially_confirmed: "bg-amber-500/15 text-amber-200 border-amber-500/30",
  disputed: "bg-orange-500/15 text-orange-200 border-orange-500/30",
  single_source_unverified: "bg-zinc-500/15 text-zinc-300 border-zinc-600/40",
  misleading: "bg-red-500/15 text-red-300 border-red-500/30",
  false: "bg-red-600/20 text-red-200 border-red-500/40",
  verified: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  false_or_misleading: "bg-red-500/15 text-red-300 border-red-500/30",
  opinion_not_fact_checkable: "bg-zinc-500/15 text-zinc-300 border-zinc-600/40",
};

export function ConfidenceBadge({ value }: { value: string }) {
  const key = value.toLowerCase();
  return (
    <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${COLORS[key] || COLORS.single_source_unverified}`}>
      {LABELS[key] || value}
    </span>
  );
}
