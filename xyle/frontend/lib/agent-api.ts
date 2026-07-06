import type { AgentPermissionMode } from "./types";
import { API_URL } from "./chat-api";

export async function startAgent(goal: string, permissionMode: AgentPermissionMode, maxSteps: number, conversationId?: string) {
  const res = await fetch(`${API_URL}/api/agent/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ goal, permission_mode: permissionMode, max_steps: maxSteps, conversation_id: conversationId }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<{ jobId: string; status: string }>;
}

export async function getAgentStatus(jobId: string) {
  const res = await fetch(`${API_URL}/api/agent/status/${jobId}`);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getAgentEvents(jobId: string, after?: string) {
  const url = new URL(`${API_URL}/api/agent/events/${jobId}`);
  if (after) url.searchParams.set("after", after);
  const res = await fetch(url.toString());
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function approveAgent(jobId: string, approvalId: string, approved: boolean, editedInstruction?: string) {
  const res = await fetch(`${API_URL}/api/agent/approve/${jobId}/${approvalId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approved, edited_instruction: editedInstruction }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function cancelAgent(jobId: string) {
  const res = await fetch(`${API_URL}/api/agent/cancel/${jobId}`, { method: "POST" });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export function pollAgentJob(
  jobId: string,
  handlers: {
    onStatus?: (status: unknown) => void;
    onEvents?: (events: unknown[]) => void;
    onComplete?: (status: unknown) => void;
    onError?: (error: Error) => void;
  },
  intervalMs = 1800,
): () => void {
  let stopped = false;
  let lastEventId: string | undefined;
  async function tick() {
    if (stopped) return;
    try {
      const status = await getAgentStatus(jobId);
      handlers.onStatus?.(status);
      const events = await getAgentEvents(jobId, lastEventId);
      if (events.length) {
        lastEventId = events[events.length - 1].id;
        handlers.onEvents?.(events);
      }
      const s = status as { status?: string };
      if (s.status === "complete" || s.status === "failed" || s.status === "cancelled") {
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
