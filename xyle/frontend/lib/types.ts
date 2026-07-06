export type WebSearchMode = "off" | "on" | "auto";
export type AgentPermissionMode = "read_only" | "workspace" | "approval_required" | "danger_full_access";

export type WebSearchSource = {
  id: string;
  title: string;
  url: string;
  snippet: string;
  sourceName?: string | null;
  publishedAt?: string | null;
};

export type WebSearchMetadata = {
  used?: boolean;
  mode?: WebSearchMode;
  provider?: string;
  mockActive?: boolean;
  searchUnavailable?: boolean;
  queries?: string[];
  results_count?: number;
  pages_read?: number;
  fetch_errors?: string[];
  sources?: WebSearchSource[];
  citations_used?: string[];
  error?: string;
  statusMessage?: string;
};
export type RetrievalDecision = {
  shouldReadUploadedFiles?: boolean;
  shouldOpenUrls?: boolean;
  shouldUseWebSearch?: boolean;
  shouldUseLocalRag?: boolean;
  shouldUseCachedWebRag?: boolean;
  shouldUseBrowserAgent?: boolean;
  freshnessRequired?: "none" | "low" | "medium" | "high";
  taskType?: string;
  entities?: string[];
  urls?: string[];
  searchQueries?: string[];
  reason?: string;
};

export type RetrievalValidSource = { url: string; title?: string; domain?: string };

export type RetrievalEvidence = {
  filesRead?: Array<{ id: string; filename: string; status: string }>;
  urlsOpened?: Array<{ url: string; status: string; title?: string; fetchedAt?: string | null; error?: string | null }>;
  webSearchesRun?: Array<{ query: string; provider: string; results_count: number }>;
  cachedSourcesUsed?: Array<{ sourceId: string; url: string; title?: string; fetchedAt?: string | null; freshnessClass?: string; isStale?: boolean }>;
  browserAgentStatus?: Array<{ url: string; status: string; detail?: string }>;
  failedAccessAttempts?: Array<{ target: string; reason: string }>;
  rejectedSources?: Array<{ url: string; reason: string; isMock?: boolean }>;
};

export type RetrievalMetadata = {
  decision?: RetrievalDecision;
  evidence?: RetrievalEvidence;
  gate?: { passed?: boolean; problems?: string[]; severity?: string };
  provider?: string;
  mockActive?: boolean;
  searchUnavailable?: boolean;
  validSources?: RetrievalValidSource[];
  validSourceCount?: number;
  pagesRead?: number;
  statusMessage?: string;
};

export type ResponseDepth = "auto" | "concise" | "balanced" | "detailed" | "deep_dive";
export type ResponseMode =
  | "general"
  | "recipe"
  | "coding"
  | "troubleshooting"
  | "tutor"
  | "research"
  | "brainstorming";

export type PipelineMetadata = {
  pipeline_mode?: string;
  settings?: Record<string, unknown>;
  stages?: string[];
  critique?: Record<string, unknown>;
  quality?: {
    score?: number;
    passed?: boolean;
    threshold?: number;
    problems?: string[];
    required_improvements?: string[];
  };
  passes?: number;
  revised?: boolean;
  latency_ms?: number;
};

export type GenerationMetadata = {
  finish_reason?: string;
  completion_tokens?: number | null;
  prompt_tokens?: number | null;
  total_tokens?: number | null;
  provider_raw_finish_reason?: string | null;
  provider_output_field?: string | null;
  generation_config?: Record<string, unknown>;
  response_depth?: string;
  response_mode?: string;
  auto_detected_mode?: string | null;
  model_warnings?: string[];
  short_answer_retry?: boolean;
  two_pass_used?: boolean;
  latency_ms?: number | null;
  char_count?: number;
  pipeline?: PipelineMetadata;
};

export type ChatRole = "system" | "user" | "assistant" | "tool";

export type ChatAttachment = {
  file_id: string;
  filename: string;
  source_type: string;
  kind: "image" | "document";
  preview_url?: string;
};

export type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
  thinking?: string;
  createdAt: string;
  attachments?: ChatAttachment[];
  codeAgent?: CodeAgentResult;
  contextDebug?: ContextDebugInfo;
  generation?: GenerationMetadata;
  webSearch?: WebSearchMetadata;
  retrieval?: RetrievalMetadata;
  statusMessage?: string;
  model3d?: Model3DArtifact;
  model3dTimeline?: Model3DTimelineStep[];
  image?: ImageArtifact;
};

export type ImageArtifact = {
  id: string;
  type: "image";
  format: string;
  path?: string;
  download_url: string;
  preview_url: string;
  source_prompt: string;
  provider: string;
  metadata: {
    width?: number | null;
    height?: number | null;
    mock?: boolean;
    prompt?: string;
  };
  created_at?: string;
};

export type ImageGenerationResult = {
  ok: boolean;
  mock?: boolean;
  message?: string;
  assistant_message?: string;
  artifact?: ImageArtifact;
  error?: string;
};

export type Model3DTimelineStep = {
  step: string;
  status?: string;
  provider?: string;
  artifact_id?: string;
  preview_url?: string;
  error?: string;
  mock_fallback?: boolean;
};

export type Model3DArtifact = {
  id: string;
  type: "model_3d";
  format: "glb" | "gltf" | "obj" | "fbx" | string;
  path?: string;
  download_url: string;
  preview_url: string;
  source_prompt: string;
  provider: string;
  metadata: {
    vertices?: number | null;
    faces?: number | null;
    textures?: string[];
    generation_options?: Record<string, unknown>;
    mock?: boolean;
    name?: string;
  };
  created_at?: string;
};

export type Model3DGenerationResult = {
  ok: boolean;
  mock?: boolean;
  conversation_id?: string;
  message?: string;
  artifact?: Model3DArtifact;
  timeline?: Model3DTimelineStep[];
  trace_id?: string;
  error?: string;
};

export type ContextDebugInfo = {
  provider?: string;
  model?: string;
  model_role?: string;
  estimated_tokens?: number;
  effort?: string;
  retrieved_code_chunks?: Array<{
    file_path: string;
    start_line: number;
    end_line: number;
    reason?: string;
  }>;
  prompt_versions?: Record<string, string>;
  generation?: GenerationMetadata;
};

export type ResponseModifier =
  | "continue"
  | "expand"
  | "more_detail"
  | "step_by_step"
  | "examples"
  | "practical"
  | "critique"
  | "regenerate_deeper";

export type CodeAgentResult = {
  status: "passed" | "failed" | "blocked";
  state: string;
  files_inspected: string[];
  files_changed: string[];
  commands_run: string[];
  validation_results: Array<{
    command: string;
    passed: boolean;
    exit_code?: number | null;
    output_summary?: string;
    skipped?: boolean;
    unavailable?: boolean;
    duration_ms?: number | null;
  }>;
  remaining_errors: string[];
  retry_count: number;
  summary: string;
  next_steps: string[];
  plan?: string;
  timeline?: Array<{ state: string }>;
};

export type ChatSession = {
  id: string;
  title: string;
  messages: ChatMessage[];
  createdAt: string;
  updatedAt: string;
  model: string;
  provider: string;
  reasoningEffort: "low" | "medium" | "high";
  temperature: number;
  ragEnabled: boolean;
  toolsEnabled: boolean;
  responseDepth: ResponseDepth;
  responseMode: ResponseMode;
  devMode: boolean;
  webSearchMode: WebSearchMode;
  agentMode: boolean;
  agentPermissionMode: AgentPermissionMode;
  agentMaxSteps: number;
  backendConversationId?: string;
};

export type ChatSettings = {
  model: string;
  provider: string;
  reasoningEffort: "low" | "medium" | "high";
  temperature: number;
  ragEnabled: boolean;
  toolsEnabled: boolean;
  responseDepth: ResponseDepth;
  responseMode: ResponseMode;
  devMode: boolean;
  webSearchMode: WebSearchMode;
  agentMode: boolean;
  agentPermissionMode: AgentPermissionMode;
  agentMaxSteps: number;
};

export type ChatRequest = {
  sessionId: string;
  messages: ChatMessage[];
  model: string;
  provider: string;
  reasoningEffort: "low" | "medium" | "high";
  temperature: number;
  ragEnabled: boolean;
  toolsEnabled: boolean;
  responseDepth: ResponseDepth;
  responseMode: ResponseMode;
  responseModifier?: ResponseModifier;
  devMode?: boolean;
  webSearchMode?: WebSearchMode;
  agentMode?: boolean;
};
