from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ResearchJobStatus = Literal[
    "queued",
    "planning",
    "searching",
    "reading",
    "analyzing",
    "verifying",
    "writing",
    "complete",
    "failed",
    "cancelled",
]

ResearchDepth = Literal["quick", "standard", "deep", "exhaustive"]
ResearchEventType = Literal[
    "plan_created",
    "search_started",
    "search_completed",
    "source_opened",
    "source_extracted",
    "note_created",
    "gap_identified",
    "verification_started",
    "report_started",
    "report_completed",
    "error",
]

NoteConfidence = Literal["low", "medium", "high"]
SourceType = Literal["web", "pdf", "uploaded_file", "local_rag", "connector"]


class SourcePreferences(BaseModel):
    officialSourcesFirst: bool = True
    primarySourcesFirst: bool = True
    recentSourcesFirst: bool = True


class SourceConfig(BaseModel):
    web: bool = True
    uploadedFiles: bool = False
    localRag: bool = False
    connectors: list[str] = Field(default_factory=list)


class ResearchStartRequest(BaseModel):
    query: str
    depth: ResearchDepth = "standard"
    sources: SourceConfig = Field(default_factory=SourceConfig)
    sourcePreferences: SourcePreferences = Field(default_factory=SourcePreferences)
    conversation_id: str | None = None


class ResearchStartResponse(BaseModel):
    jobId: str
    status: ResearchJobStatus = "queued"


class ResearchPlanData(BaseModel):
    objective: str
    assumptions: list[str] = Field(default_factory=list)
    subquestions: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    source_preferences: dict[str, Any] = Field(default_factory=dict)
    expected_output_format: str = ""


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str = ""
    published_at: str | None = None
    source_name: str | None = None


class ExtractedNote(BaseModel):
    claim: str
    summary: str = ""
    quote: str = ""
    confidence: NoteConfidence = "medium"
    relevance_score: float = 0.5


class GapAnalysisResult(BaseModel):
    unanswered_subquestions: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    claims_needing_sources: list[str] = Field(default_factory=list)
    additional_search_queries: list[str] = Field(default_factory=list)
    enough_evidence: bool = False


class VerificationResult(BaseModel):
    unsupported_claims: list[str] = Field(default_factory=list)
    weak_claims: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    recommended_edits: list[str] = Field(default_factory=list)


class ResearchEventOut(BaseModel):
    id: str
    job_id: str
    timestamp: datetime
    type: ResearchEventType
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResearchStatusOut(BaseModel):
    jobId: str
    user_query: str
    status: ResearchJobStatus
    depth: ResearchDepth
    created_at: datetime
    updated_at: datetime
    error_message: str | None = None
    final_report_id: str | None = None
    plan: ResearchPlanData | None = None
    stats: dict[str, Any] = Field(default_factory=dict)


class ResearchReportOut(BaseModel):
    jobId: str
    report_id: str
    markdown: str
    sources_used: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    created_at: datetime
    debug: dict[str, Any] = Field(default_factory=dict)


DEPTH_LIMITS: dict[str, dict[str, int]] = {
    "quick": {"max_rounds": 1, "max_queries_per_round": 3, "max_sources_total": 5},
    "standard": {"max_rounds": 2, "max_queries_per_round": 5, "max_sources_total": 15},
    "deep": {"max_rounds": 3, "max_queries_per_round": 8, "max_sources_total": 30},
    "exhaustive": {"max_rounds": 5, "max_queries_per_round": 10, "max_sources_total": 60},
}
