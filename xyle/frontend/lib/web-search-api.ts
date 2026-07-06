import type { WebSearchSource } from "./types";
import { API_URL } from "./chat-api";

export async function searchWeb(query: string, maxResults = 8) {
  const res = await fetch(`${API_URL}/api/web/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, maxResults }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<{ query: string; results: WebSearchSource[] }>;
}

export async function readWebPage(url: string) {
  const res = await fetch(`${API_URL}/api/web/read`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}
