import { ConfidenceBadge } from "@/components/shared/ConfidenceBadge";

type Row = {
  claim_text: string;
  claim_type?: string;
  verification?: {
    verdict: string;
    confidence_explanation?: string;
    sources_checked_count?: number;
  } | null;
};

export function ClaimVerificationTable({ claims }: { claims: Row[] }) {
  if (!claims.length) return <p className="text-sm text-zinc-500">No checkable claims extracted.</p>;
  return (
    <div className="overflow-x-auto rounded-xl border border-zinc-800">
      <table className="min-w-full text-sm">
        <thead className="bg-zinc-900/80 text-left text-xs uppercase tracking-wide text-zinc-500">
          <tr>
            <th className="px-4 py-3">Claim</th>
            <th className="px-4 py-3">Type</th>
            <th className="px-4 py-3">Verdict</th>
            <th className="px-4 py-3">Notes</th>
          </tr>
        </thead>
        <tbody>
          {claims.map((claim) => (
            <tr key={claim.claim_text} className="border-t border-zinc-800">
              <td className="px-4 py-3 text-zinc-200">{claim.claim_text}</td>
              <td className="px-4 py-3 text-zinc-500">{claim.claim_type}</td>
              <td className="px-4 py-3">
                {claim.verification ? <ConfidenceBadge value={claim.verification.verdict} /> : "—"}
              </td>
              <td className="px-4 py-3 text-zinc-500">{claim.verification?.confidence_explanation}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
