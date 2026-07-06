import { API_URL, formatApiError } from "@/lib/chat-api";

export type NewsVideo = {
  video_id: string;
  title: string;
  url: string;
  embed_url: string;
  thumbnail_url: string;
  channel_name?: string;
  category?: string;
  published_at?: string | null;
};

export type NewsDigestMetadata = {
  hero_image_url?: string | null;
  featured_videos?: NewsVideo[];
  story_count?: number;
  categories?: string[];
  [key: string]: unknown;
};

export type NewsDigestSummary = {
  id: string;
  title: string;
  slug: string;
  run_type: string;
  date: string;
  date_display?: string;
  published_at?: string;
  published_at_display?: string;
  metadata?: NewsDigestMetadata;
};

export type NewsDigest = NewsDigestSummary & {
  markdown: string;
  html?: string;
  status: string;
};

export type NewsSourceRef = { title: string; url: string; publisher?: string; image_url?: string | null };

export type NewsStory = {
  id: string;
  title: string;
  slug: string;
  category: string;
  short_summary?: string;
  importance_score: number;
  confidence: string;
  image_url?: string | null;
  sources: NewsSourceRef[];
  videos?: NewsVideo[];
  reddit_pulse?: Array<{ subreddit: string; title: string; url: string; score: number }>;
};

export async function fetchLatestDigest(): Promise<{ digest: NewsDigest | null; message?: string }> {
  const res = await fetch(`${API_URL}/api/news/latest`, { cache: "no-store" });
  const data = await res.json();
  return { digest: data.digest, message: data.message };
}

export async function fetchDigests(limit = 30): Promise<NewsDigestSummary[]> {
  const res = await fetch(`${API_URL}/api/news/digests?limit=${limit}`, { cache: "no-store" });
  const data = await res.json();
  return data.digests || [];
}

export async function fetchDigest(slug: string): Promise<{ digest: NewsDigest; stories: NewsStory[] }> {
  const res = await fetch(`${API_URL}/api/news/digests/${slug}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Digest not found");
  const data = await res.json();
  return { digest: data.digest, stories: data.stories || [] };
}

export async function runNewsDigest(runType = "manual"): Promise<{ ok: boolean; job_id: string; digest?: NewsDigest }> {
  const res = await fetch(`${API_URL}/api/news/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_type: runType }),
  });
  const text = await res.text();
  let data: { detail?: string; error?: string; ok?: boolean; job_id?: string; digest?: NewsDigest } = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = {};
  }
  if (!res.ok) {
    if (res.status === 404) {
      throw new Error(
        "News API not found. Restart the Xyle backend (uvicorn app.main:app --reload --port 8000) so /api/news routes load.",
      );
    }
    throw new Error(formatApiError(text) || data.detail || data.error || "News run failed");
  }
  return data as { ok: boolean; job_id: string; digest?: NewsDigest };
}

export async function fetchNewsSources() {
  const res = await fetch(`${API_URL}/api/news/sources`, { cache: "no-store" });
  const data = await res.json();
  return data.sources || [];
}
