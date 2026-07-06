import type { ChatSession, ChatSettings } from "./types";
import { generateId } from "./utils";

export const SESSIONS_KEY = "xyle.chat.sessions";
export const ACTIVE_SESSION_KEY = "xyle.chat.activeSessionId";

export const DEFAULT_SETTINGS: ChatSettings = {
  model: "xyle-local",
  provider: "exile-ai",
  reasoningEffort: "high",
  temperature: 0.6,
  ragEnabled: true,
  toolsEnabled: true,
  responseDepth: "auto",
  responseMode: "general",
  devMode: false,
  webSearchMode: "auto",
  agentMode: false,
  agentPermissionMode: "read_only",
  agentMaxSteps: 12,
};

export function createEmptySession(overrides?: Partial<ChatSettings>): ChatSession {
  const now = new Date().toISOString();
  return {
    id: generateId(),
    title: "New chat",
    messages: [],
    createdAt: now,
    updatedAt: now,
    ...DEFAULT_SETTINGS,
    ...overrides,
  };
}

export function loadSessions(): ChatSession[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = localStorage.getItem(SESSIONS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as ChatSession[];
    if (!Array.isArray(parsed)) return [];
    return parsed.map((session) => ({
      ...DEFAULT_SETTINGS,
      ...session,
      // Reasoning effort, depth, and mode are always auto/high now — force
      // them so older persisted sessions don't keep stale manual choices.
      reasoningEffort: "high" as const,
      responseDepth: "auto" as const,
      responseMode: "general" as const,
      devMode: session.devMode ?? DEFAULT_SETTINGS.devMode,
      webSearchMode: session.webSearchMode ?? DEFAULT_SETTINGS.webSearchMode,
      agentMode: session.agentMode ?? DEFAULT_SETTINGS.agentMode,
      agentPermissionMode: session.agentPermissionMode ?? DEFAULT_SETTINGS.agentPermissionMode,
      agentMaxSteps: session.agentMaxSteps ?? DEFAULT_SETTINGS.agentMaxSteps,
    }));
  } catch {
    return [];
  }
}

export function saveSessions(sessions: ChatSession[]): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(SESSIONS_KEY, JSON.stringify(sessions));
}

export function loadActiveSessionId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(ACTIVE_SESSION_KEY);
}

export function saveActiveSessionId(id: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(ACTIVE_SESSION_KEY, id);
}

export function titleFromMessage(content: string): string {
  const cleaned = content.trim().replace(/\s+/g, " ");
  if (!cleaned) return "New chat";
  return cleaned.length <= 40 ? cleaned : `${cleaned.slice(0, 40)}…`;
}

export function searchSessions(sessions: ChatSession[], query: string): ChatSession[] {
  const q = query.trim().toLowerCase();
  if (!q) return sessions;
  return sessions.filter((session) => {
    if (session.title.toLowerCase().includes(q)) return true;
    return session.messages.some((m) => m.content.toLowerCase().includes(q));
  });
}

export function sortSessionsByUpdated(sessions: ChatSession[]): ChatSession[] {
  return [...sessions].sort(
    (a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime(),
  );
}

export function upsertSession(sessions: ChatSession[], session: ChatSession): ChatSession[] {
  const idx = sessions.findIndex((s) => s.id === session.id);
  if (idx === -1) return [session, ...sessions];
  const next = [...sessions];
  next[idx] = session;
  return sortSessionsByUpdated(next);
}

export function deleteSessionById(sessions: ChatSession[], id: string): ChatSession[] {
  return sessions.filter((s) => s.id !== id);
}
