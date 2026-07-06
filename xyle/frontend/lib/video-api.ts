import { API_URL } from "@/lib/chat-api";

export type VideoFeedItem = {
  id: string;
  youtube_video_id: string;
  title: string;
  channel_name?: string;
  thumbnail_url?: string;
  category: string;
  embed_url?: string;
  crap_meter: { percentage: number; label: string; emoji: string };
  recommendation: string;
};

export type VideoDetail = {
  id: string;
  youtube_video_id: string;
  url: string;
  title: string;
  description?: string;
  channel_name?: string;
  embed_url?: string;
  view_count?: number;
  comment_count?: number;
  transcript_status?: string;
  crap_meter: { percentage: number; label: string; emoji: string; breakdown?: Record<string, number> };
  recommendation: string;
  summary?: string;
};

export async function fetchVideoFeed(params?: { sort?: string; category?: string; limit?: number }) {
  const q = new URLSearchParams();
  if (params?.sort) q.set("sort", params.sort);
  if (params?.category) q.set("category", params.category);
  if (params?.limit) q.set("limit", String(params.limit));
  const res = await fetch(`${API_URL}/api/video/feed?${q}`, { cache: "no-store" });
  const data = await res.json();
  return (data.items || []) as VideoFeedItem[];
}

export async function analyzeVideo(url: string, category = "general") {
  const res = await fetch(`${API_URL}/api/video/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, category }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Analysis failed");
  return data;
}

export async function fetchVideoDetail(videoId: string) {
  const res = await fetch(`${API_URL}/api/video/${videoId}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Video not found");
  return await res.json();
}

export async function fetchVideoReport(videoId: string) {
  const res = await fetch(`${API_URL}/api/video/${videoId}/report`, { cache: "no-store" });
  if (!res.ok) return null;
  const data = await res.json();
  return data.report;
}
