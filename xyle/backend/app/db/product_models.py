"""News desk and YouTube intelligence product models."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, _utcnow


class NewsJob(Base):
    __tablename__ = "news_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_type: Mapped[str] = mapped_column(String(32), default="manual")
    status: Mapped[str] = mapped_column(String(32), default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class NewsSource(Base):
    __tablename__ = "news_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(256))
    type: Mapped[str] = mapped_column(String(32))
    url: Mapped[str] = mapped_column(String(2048), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[str] = mapped_column(String(64), default="general")
    credibility_tier: Mapped[int] = mapped_column(Integer, default=3)
    country: Mapped[str | None] = mapped_column(String(8), nullable=True)
    language: Mapped[str] = mapped_column(String(16), default="en")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(512))
    url: Mapped[str] = mapped_column(String(2048))
    author: Mapped[str | None] = mapped_column(String(256), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(256), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    cleaned_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(64), default="general")
    canonical_story_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)


class RedditPost(Base):
    __tablename__ = "reddit_posts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    subreddit: Mapped[str] = mapped_column(String(128))
    reddit_post_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(512))
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    permalink: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    score: Mapped[int] = mapped_column(Integer, default=0)
    num_comments: Mapped[int] = mapped_column(Integer, default=0)
    created_utc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    selftext: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    canonical_story_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)


class RedditComment(Base):
    __tablename__ = "reddit_comments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    reddit_comment_id: Mapped[str] = mapped_column(String(64), index=True)
    post_id: Mapped[str] = mapped_column(String(36), index=True)
    parent_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    body: Mapped[str] = mapped_column(Text)
    score: Mapped[int] = mapped_column(Integer, default=0)
    created_utc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    analysis_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class NewsStoryCluster(Base):
    __tablename__ = "news_story_clusters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(512))
    slug: Mapped[str] = mapped_column(String(256), index=True)
    category: Mapped[str] = mapped_column(String(64), default="top")
    short_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    importance_score: Mapped[float] = mapped_column(Float, default=0.0)
    user_relevance_score: Mapped[float] = mapped_column(Float, default=0.0)
    global_impact_score: Mapped[float] = mapped_column(Float, default=0.0)
    novelty_score: Mapped[float] = mapped_column(Float, default=0.0)
    noise_score: Mapped[float] = mapped_column(Float, default=0.0)
    source_quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_strength_score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="candidate")
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    story_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class NewsClaim(Base):
    __tablename__ = "news_claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    story_cluster_id: Mapped[str] = mapped_column(String(36), index=True)
    claim_text: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[str] = mapped_column(String(32), default="fact")
    confidence: Mapped[str] = mapped_column(String(32), default="single_source_unverified")
    confidence_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_source_available: Mapped[bool] = mapped_column(Boolean, default=False)


class NewsClaimEvidence(Base):
    __tablename__ = "news_claim_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    claim_id: Mapped[str] = mapped_column(String(36), index=True)
    source_type: Mapped[str] = mapped_column(String(32))
    source_ref_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    supports_or_contradicts: Mapped[str] = mapped_column(String(32), default="contextual")
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)


class NewsDigest(Base):
    __tablename__ = "news_digests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(512))
    slug: Mapped[str] = mapped_column(String(256), unique=True, index=True)
    run_type: Mapped[str] = mapped_column(String(32), default="daily")
    digest_date: Mapped[date] = mapped_column(Date, default=lambda: datetime.now(timezone.utc).date())
    markdown: Mapped[str] = mapped_column(Text)
    html: Mapped[str | None] = mapped_column(Text, nullable=True)
    digest_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class YouTubeVideo(Base):
    __tablename__ = "youtube_videos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    youtube_video_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    url: Mapped[str] = mapped_column(String(512))
    title: Mapped[str] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    channel_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    channel_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    view_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    like_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    category: Mapped[str] = mapped_column(String(64), default="general")
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    embed_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    analysis_status: Mapped[str] = mapped_column(String(32), default="pending")


class YouTubeTranscript(Base):
    __tablename__ = "youtube_transcripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id: Mapped[str] = mapped_column(String(36), index=True)
    source: Mapped[str] = mapped_column(String(32), default="unavailable")
    language: Mapped[str] = mapped_column(String(16), default="en")
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    segments_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    confidence_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class YouTubeComment(Base):
    __tablename__ = "youtube_comments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id: Mapped[str] = mapped_column(String(36), index=True)
    youtube_comment_id: Mapped[str] = mapped_column(String(64), index=True)
    parent_comment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author_display_name_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    like_count: Mapped[int] = mapped_column(Integer, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_reply: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class YouTubeCommentAnalysis(Base):
    __tablename__ = "youtube_comment_analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    comment_id: Mapped[str] = mapped_column(String(36), index=True)
    sentiment: Mapped[str] = mapped_column(String(16), default="neutral")
    stance_toward_video: Mapped[str] = mapped_column(String(16), default="unclear")
    emotion: Mapped[str] = mapped_column(String(32), default="other")
    toxicity: Mapped[str] = mapped_column(String(16), default="none")
    spam_or_botlike: Mapped[bool] = mapped_column(Boolean, default=False)
    topic_label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    political_entity_mentions_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    stance_by_entity_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confidence: Mapped[str] = mapped_column(String(16), default="medium")


class YouTubeCommentCluster(Base):
    __tablename__ = "youtube_comment_clusters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id: Mapped[str] = mapped_column(String(36), index=True)
    topic_label: Mapped[str] = mapped_column(String(128))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    comment_count: Mapped[int] = mapped_column(Integer, default=0)
    representative_comment_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    sentiment_distribution_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    stance_distribution_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class YouTubeVideoClaim(Base):
    __tablename__ = "youtube_video_claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id: Mapped[str] = mapped_column(String(36), index=True)
    claim_text: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[str] = mapped_column(String(32), default="fact")
    transcript_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp_start: Mapped[float | None] = mapped_column(Float, nullable=True)
    timestamp_end: Mapped[float | None] = mapped_column(Float, nullable=True)
    importance_score: Mapped[float] = mapped_column(Float, default=0.5)


class YouTubeClaimVerification(Base):
    __tablename__ = "youtube_claim_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    claim_id: Mapped[str] = mapped_column(String(36), index=True)
    verdict: Mapped[str] = mapped_column(String(32), default="single_source_unverified")
    confidence_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    sources_checked_count: Mapped[int] = mapped_column(Integer, default=0)
    primary_source_available: Mapped[bool] = mapped_column(Boolean, default=False)


class YouTubeVideoScore(Base):
    __tablename__ = "youtube_video_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id: Mapped[str] = mapped_column(String(36), index=True)
    crap_percentage: Mapped[int] = mapped_column(Integer, default=50)
    reliability_score: Mapped[float] = mapped_column(Float, default=0.5)
    evidence_score: Mapped[float] = mapped_column(Float, default=0.5)
    clickbait_score: Mapped[float] = mapped_column(Float, default=0.0)
    ragebait_score: Mapped[float] = mapped_column(Float, default=0.0)
    outdated_score: Mapped[float] = mapped_column(Float, default=0.0)
    comment_quality_score: Mapped[float] = mapped_column(Float, default=0.5)
    recommendation: Mapped[str] = mapped_column(String(32), default="research_more")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    score_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class YouTubeVideoReport(Base):
    __tablename__ = "youtube_video_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id: Mapped[str] = mapped_column(String(36), index=True)
    markdown: Mapped[str] = mapped_column(Text)
    html: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class VideoAnalysisJob(Base):
    __tablename__ = "video_analysis_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    youtube_video_id: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
