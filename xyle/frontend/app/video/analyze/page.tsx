"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { analyzeVideo } from "@/lib/video-api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export default function VideoAnalyzePage() {
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  return (
    <main className="mx-auto max-w-2xl px-4 py-8">
      <h1 className="text-2xl font-semibold text-zinc-100">Analyze YouTube video</h1>
      <p className="mt-2 text-sm text-zinc-400">
        Fetches metadata, transcript when available, sampled comments, claim checks, and Crap Meter score.
      </p>
      <div className="mt-6 flex gap-2">
        <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=..." />
        <Button
          disabled={loading || !url.trim()}
          onClick={async () => {
            setLoading(true);
            setError(null);
            try {
              const result = await analyzeVideo(url.trim());
              router.push(`/video/${result.youtube_video_id}`);
            } catch (err) {
              setError(err instanceof Error ? err.message : "Analysis failed");
            } finally {
              setLoading(false);
            }
          }}
        >
          {loading ? "Analyzing…" : "Analyze"}
        </Button>
      </div>
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
    </main>
  );
}
