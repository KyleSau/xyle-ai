export function TranscriptStatusBadge({ status }: { status?: string }) {
  const label = status || "unavailable";
  return (
    <span className="inline-flex rounded-full border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-xs text-zinc-300">
      Transcript: {label.replace(/_/g, " ")}
    </span>
  );
}
