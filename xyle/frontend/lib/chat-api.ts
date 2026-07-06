import type { ChatRequest, GenerationMetadata, RetrievalMetadata, WebSearchMetadata } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export type StreamHandlers = {
  onChunk: (chunk: string, fullText: string) => void;
  onThinking?: (chunk: string, fullThinking: string) => void;
  onReplace?: (fullText: string) => void;
  onWebSearch?: (update: WebSearchMetadata) => void;
  onRetrieval?: (update: RetrievalMetadata) => void;
  onStatus?: (phase: string, message: string) => void;
  onDone: (fullText: string, meta?: ChatResponseMeta) => void;
  onError: (error: Error) => void;
};

export type ChatResponseMeta = {
  conversationId?: string;
  codeAgent?: import("./types").CodeAgentResult;
  contextDebug?: import("./types").ContextDebugInfo;
  generation?: GenerationMetadata;
  webSearch?: WebSearchMetadata;
  retrieval?: RetrievalMetadata;
};

type BackendChatPayload = {
  conversation_id?: string;
  message: string;
  model?: string;
  provider?: string;
  reasoning_effort: string;
  tool_mode: string;
  stream: boolean;
  temperature?: number;
  ragEnabled?: boolean;
  response_depth: string;
  response_mode: string;
  response_modifier?: string;
  enable_two_pass?: boolean;
  web_search_mode?: string;
  webSearchMode?: string;
};

type BackendChatResponse = {
  answer?: string;
  content?: string;
  conversation_id?: string;
  status?: string;
  code_agent?: import("./types").CodeAgentResult;
  context_debug?: import("./types").ContextDebugInfo;
  generation?: GenerationMetadata;
};

type SseEvent = {
  type?: string;
  content?: string;
  conversation_id?: string;
  generation?: GenerationMetadata;
  web_search?: WebSearchMetadata;
  phase?: string;
  message?: string;
  queries?: string[];
  sources?: WebSearchMetadata["sources"];
  decision?: RetrievalMetadata["decision"];
  evidence?: RetrievalMetadata["evidence"];
  validSources?: RetrievalMetadata["validSources"];
  provider?: string;
  mockActive?: boolean;
  searchUnavailable?: boolean;
  problems?: string[];
};

function mapReasoningEffort(effort: ChatRequest["reasoningEffort"]): string {
  const map = { low: "fast", medium: "normal", high: "deep" } as const;
  return map[effort];
}

function mapToolMode(toolsEnabled: boolean): string {
  return toolsEnabled ? "ask_before_tools" : "tools_off";
}

function resolveModel(model: string): string | undefined {
  if (!model || model === "xyle-local") return undefined;
  return model;
}

function getLastUserMessage(messages: ChatRequest["messages"]): string {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === "user" && messages[i].content.trim()) {
      return messages[i].content.trim();
    }
  }
  throw new Error("No user message to send.");
}

export function toBackendPayload(
  request: ChatRequest,
  backendConversationId?: string,
  stream = true,
): BackendChatPayload {
  return {
    conversation_id: backendConversationId || undefined,
    message: getLastUserMessage(request.messages),
    model: resolveModel(request.model),
    provider: request.provider || undefined,
    reasoning_effort: mapReasoningEffort(request.reasoningEffort),
    tool_mode: mapToolMode(request.toolsEnabled),
    stream,
    temperature: request.temperature,
    ragEnabled: request.ragEnabled,
    response_depth: request.responseDepth,
    response_mode: request.responseMode,
    response_modifier: request.responseModifier,
    enable_two_pass: request.responseDepth === "deep_dive" ? true : undefined,
    webSearchMode: request.webSearchMode ?? "auto",
  };
}

export function formatApiError(text: string): string {
  try {
    const json = JSON.parse(text) as { detail?: unknown; answer?: string };
    if (typeof json.detail === "string") return json.detail;
    if (Array.isArray(json.detail)) {
      const msgs = json.detail
        .map((item) => (typeof item === "object" && item && "msg" in item ? String(item.msg) : ""))
        .filter(Boolean);
      if (msgs.length) return msgs.join(". ");
    }
  } catch {
    /* plain text */
  }
  return text.length > 280 ? `${text.slice(0, 280)}…` : text;
}

function parseJsonContent(text: string): { content: string; meta?: ChatResponseMeta } | null {
  try {
    const json = JSON.parse(text) as BackendChatResponse;
    const content = json.answer ?? json.content;
    if (typeof content === "string") {
      return {
        content,
        meta: {
          conversationId: json.conversation_id,
          codeAgent: json.code_agent,
          contextDebug: json.context_debug,
          generation: json.generation,
        },
      };
    }
  } catch {
    /* not JSON */
  }
  return null;
}

function parseSseEvent(line: string): SseEvent | null {
  if (!line.startsWith("data: ")) return null;
  const payload = line.slice(6).trim();
  if (!payload || payload === "[DONE]") return null;
  try {
    return JSON.parse(payload) as SseEvent;
  } catch {
    return { type: "token", content: payload };
  }
}

export async function sendChatMessage(
  request: ChatRequest,
  handlers: StreamHandlers,
  signal?: AbortSignal,
  backendConversationId?: string,
): Promise<{ content: string; conversationId?: string; generation?: GenerationMetadata }> {
  const payload = toBackendPayload(request, backendConversationId, true);

  const res = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream, application/json, text/plain" },
    body: JSON.stringify(payload),
    signal,
  });

  if (!res.ok) {
    const errText = await res.text().catch(() => res.statusText);
    throw new Error(formatApiError(errText) || `Request failed (${res.status})`);
  }

  const contentType = res.headers.get("content-type") || "";

  if (contentType.includes("application/json")) {
    const text = await res.text();
    const parsed = parseJsonContent(text);
    const content = parsed?.content ?? text;
    const meta = parsed?.meta;
    handlers.onChunk(content, content);
    handlers.onDone(content, meta);
    return { content, conversationId: meta?.conversationId, generation: meta?.generation };
  }

  if (!res.body) {
    const text = await res.text();
    const parsed = parseJsonContent(text);
    const content = parsed?.content ?? text;
    handlers.onChunk(content, content);
    handlers.onDone(content, parsed?.meta);
    return { content, conversationId: parsed?.meta?.conversationId, generation: parsed?.meta?.generation };
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let fullText = "";
  let fullThinking = "";
  let buffer = "";
  let conversationId = backendConversationId;
  let generation: GenerationMetadata | undefined;
  let webSearch: WebSearchMetadata | undefined;
  let retrieval: RetrievalMetadata | undefined;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const line of lines) {
      const trimmed = line.trim();
      const event = parseSseEvent(trimmed);
      if (!event) continue;

      if (event.conversation_id) conversationId = event.conversation_id;

      if (event.type === "thinking") {
        if (typeof event.content === "string" && event.content) {
          fullThinking += event.content;
        }
        handlers.onThinking?.(event.content || "", fullThinking);
        continue;
      }

      if (event.type === "replace" && typeof event.content === "string") {
        fullText = event.content;
        handlers.onReplace?.(fullText);
        handlers.onChunk("", fullText);
        continue;
      }

      if (event.type === "status") {
        handlers.onStatus?.(event.phase || "", event.message || "");
        continue;
      }

      if (event.type === "web_search") {
        webSearch = {
          ...(webSearch || {}),
          used: true,
          statusMessage: event.message,
          queries: event.queries ?? webSearch?.queries,
          sources: event.sources ?? webSearch?.sources,
        };
        handlers.onWebSearch?.(webSearch);
        continue;
      }

      if (event.type === "retrieval") {
        retrieval = {
          ...(retrieval || {}),
          statusMessage: event.message ?? retrieval?.statusMessage,
          decision: event.decision ?? retrieval?.decision,
          evidence: event.evidence ?? retrieval?.evidence,
          provider: event.provider ?? retrieval?.provider,
          mockActive: event.mockActive ?? retrieval?.mockActive,
          searchUnavailable: event.searchUnavailable ?? retrieval?.searchUnavailable,
          validSources: event.validSources ?? retrieval?.validSources,
        };
        if (event.phase === "gate") {
          retrieval = { ...retrieval, gate: { passed: false, problems: event.problems } };
        }
        handlers.onRetrieval?.(retrieval);
        continue;
      }

      if (event.type === "done") {
        if (event.generation) generation = event.generation;
        if (event.web_search) webSearch = event.web_search;
        continue;
      }

      if (event.type === "token" && typeof event.content === "string") {
        fullText += event.content;
        handlers.onChunk(event.content, fullText);
      } else if (typeof event.content === "string") {
        fullText += event.content;
        handlers.onChunk(event.content, fullText);
      }
    }
  }

  if (buffer.trim()) {
    const event = parseSseEvent(buffer.trim());
    if (event?.type === "token" && event.content) {
      fullText += event.content;
      handlers.onChunk(event.content, fullText);
    }
    if (event?.type === "done") {
      if (event.generation) generation = event.generation;
      if (event.web_search) webSearch = event.web_search;
    }
  }

  const meta: ChatResponseMeta = {
    conversationId,
    generation,
    webSearch: webSearch || (generation?.generation_config as { web_search?: WebSearchMetadata })?.web_search,
    retrieval: retrieval || (generation?.generation_config as { retrieval?: RetrievalMetadata })?.retrieval,
  };
  handlers.onDone(fullText, meta);
  return { content: fullText, conversationId, generation };
}

export async function deleteConversation(conversationId: string): Promise<void> {
  const res = await fetch(`${API_URL}/api/conversations/${encodeURIComponent(conversationId)}`, {
    method: "DELETE",
  });
  if (!res.ok && res.status !== 404) {
    const errText = await res.text().catch(() => res.statusText);
    throw new Error(formatApiError(errText) || `Delete failed (${res.status})`);
  }
}
