type EvidencePanelProps = {
  quote?: string;
  explanation?: string;
};

export function EvidencePanel({ quote, explanation }: EvidencePanelProps) {
  if (!quote && !explanation) return null;
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950/50 p-3 text-sm text-zinc-300">
      {quote && <blockquote className="border-l-2 border-zinc-600 pl-3 italic text-zinc-400">{quote}</blockquote>}
      {explanation && <p className="mt-2 text-xs text-zinc-500">{explanation}</p>}
    </div>
  );
}
