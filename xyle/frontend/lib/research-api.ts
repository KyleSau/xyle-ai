import type {
  ResearchDepth,
  ResearchEvent,
  ResearchReport,
  ResearchSourceConfig,
  ResearchSourcePreferences,
  ResearchStartRequest,
  ResearchStatus,
} from "./research-types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function startResearch(request: ResearchStartRequest): Promise<{ jobId: string; status: string }> {
  const res = await fetch(`${API_URL}/api/research/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Research start failed (${res.status})`);
  }
  const data = (await res.json()) as { jobId: string; status: string };
  return data;
}

export async function getResearchStatus(jobId: string): Promise<ResearchStatus> {
  const res = await fetch(`${API_URL}/api/research/status/${jobId}`);
  if (!res.ok) throw new Error(`Status fetch failed (${res.status})`);
  return res.json();
}

export async function getResearchEvents(jobId: string, after?: string): Promise<ResearchEvent[]> {
  const url = new URL(`${API_URL}/api/research/events/${jobId}`);
  if (after) url.searchParams.set("after", after);
  const res = await fetch(url.toString());
  if (!res.ok) throw new Error(`Events fetch failed (${res.status})`);
  return res.json();
}

export async function getResearchReport(jobId: string): Promise<ResearchReport> {
  const res = await fetch(`${API_URL}/api/research/report/${jobId}`);
  if (!res.ok) throw new Error(`Report fetch failed (${res.status})`);
  return res.json();
}

export async function getResearchSources(jobId: string): Promise<{ sources: ResearchReport["sources_used"]; notes: unknown[] }> {
  const res = await fetch(`${API_URL}/api/research/sources/${jobId}`);
  if (!res.ok) throw new Error(`Sources fetch failed (${res.status})`);
  return res.json();
}

export async function cancelResearch(jobId: string): Promise<void> {
  const res = await fetch(`${API_URL}/api/research/cancel/${jobId}`, { method: "POST" });
  if (!res.ok) throw new Error(`Cancel failed (${res.status})`);
}

export function defaultResearchRequest(
  query: string,
  depth: ResearchDepth = "standard",
): ResearchStartRequest {
  return {
    query,
    depth,
    sources: {
      web: true,
      uploadedFiles: false,
      localRag: false,
      connectors: [],
    } satisfies ResearchSourceConfig,
    sourcePreferences: {
      officialSourcesFirst: true,
      primarySourcesFirst: true,
      recentSourcesFirst: true,
    } satisfies ResearchSourcePreferences,
  };
}

export function pollResearchJob(
  jobId: string,
  handlers: {
    onStatus?: (status: ResearchStatus) => void;
    onEvents?: (events: ResearchEvent[]) => void;
    onComplete?: (status: ResearchStatus) => void;
    onError?: (error: Error) => void;
  },
  intervalMs = 2000,
): () => void {
  let stopped = false;
  let lastEventId: string | undefined;

  async function tick() {
    if (stopped) return;
    try {
      const status = await getResearchStatus(jobId);
      handlers.onStatus?.(status);
      const events = await getResearchEvents(jobId, lastEventId);
      if (events.length) {
        lastEventId = events[events.length - 1].id;
        handlers.onEvents?.(events);
      }
      if (status.status === "complete" || status.status === "failed" || status.status === "cancelled") {
        handlers.onComplete?.(status);
        return;
      }
    } catch (error) {
      handlers.onError?.(error instanceof Error ? error : new Error(String(error)));
      return;
    }
    if (!stopped) setTimeout(tick, intervalMs);
  }

  void tick();
  return () => {
    stopped = true;
  };
}
