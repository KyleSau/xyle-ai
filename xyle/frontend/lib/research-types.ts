export type ResearchDepth = "quick" | "standard" | "deep" | "exhaustive";

export type ResearchJobStatus =
  | "queued"
  | "planning"
  | "searching"
  | "reading"
  | "analyzing"
  | "verifying"
  | "writing"
  | "complete"
  | "failed"
  | "cancelled";

export type ResearchEventType =
  | "plan_created"
  | "search_started"
  | "search_completed"
  | "source_opened"
  | "source_extracted"
  | "note_created"
  | "gap_identified"
  | "verification_started"
  | "report_started"
  | "report_completed"
  | "error";

export type ResearchSourceConfig = {
  web: boolean;
  uploadedFiles: boolean;
  localRag: boolean;
  connectors: string[];
};

export type ResearchSourcePreferences = {
  officialSourcesFirst: boolean;
  primarySourcesFirst: boolean;
  recentSourcesFirst: boolean;
};

export type ResearchStartRequest = {
  query: string;
  depth: ResearchDepth;
  sources: ResearchSourceConfig;
  sourcePreferences: ResearchSourcePreferences;
  conversation_id?: string;
};

export type ResearchPlan = {
  objective: string;
  assumptions: string[];
  subquestions: string[];
  search_queries: string[];
  source_preferences: Record<string, unknown>;
  expected_output_format: string;
};

export type ResearchEvent = {
  id: string;
  job_id: string;
  timestamp: string;
  type: ResearchEventType | "done";
  message: string;
  metadata: Record<string, unknown>;
  status?: ResearchJobStatus;
};

export type ResearchStatus = {
  jobId: string;
  user_query: string;
  status: ResearchJobStatus;
  depth: ResearchDepth;
  created_at: string;
  updated_at: string;
  error_message?: string | null;
  final_report_id?: string | null;
  plan?: ResearchPlan | null;
  stats: Record<string, unknown>;
};

export type ResearchSource = {
  id: string;
  label: string;
  title: string;
  url: string;
  publisher?: string | null;
  source_type: string;
  relevance_score?: number | null;
  fetch_error?: string | null;
};

export type ResearchNote = {
  id: string;
  source_id: string;
  claim: string;
  summary?: string | null;
  quote?: string | null;
  confidence: string;
  relevance_score?: number | null;
};

export type ResearchReport = {
  jobId: string;
  report_id: string;
  markdown: string;
  sources_used: ResearchSource[];
  citations: Array<Record<string, unknown>>;
  created_at: string;
  debug: Record<string, unknown>;
};
