"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { runNewsDigest } from "@/lib/news-api";
import { Button } from "@/components/ui/button";

export function NewsRunButton() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  return (
    <div className="flex flex-col items-end gap-2">
      <Button
        disabled={loading}
        onClick={async () => {
          setLoading(true);
          setError(null);
          try {
            const result = await runNewsDigest("manual");
            if (result.digest?.slug) router.push(`/news/${result.digest.slug}`);
            else router.refresh();
          } catch (err) {
            setError(err instanceof Error ? err.message : "Run failed");
          } finally {
            setLoading(false);
          }
        }}
      >
        {loading ? "Running news desk…" : "Run news desk"}
      </Button>
      {error && <p className="text-xs text-red-400">{error}</p>}
    </div>
  );
}
