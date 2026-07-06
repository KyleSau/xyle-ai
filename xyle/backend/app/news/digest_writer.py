from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.news.dates import brief_title
from app.news.store import NewsStore, load_yaml
from app.research.llm import get_research_provider, llm_text


async def write_digest(
    *,
    run_type: str,
    clusters: list[dict],
    noise_filtered: list[str],
    reddit_pulse: list[dict],
    store: NewsStore | None = None,
) -> tuple[str, dict[str, Any]]:
    store = store or NewsStore()
    prefs = load_yaml("news_preferences.yaml")
    today = datetime.now(timezone.utc).date()
    selected = [c for c in clusters if c["cluster"].status == "selected"]
    selected.sort(key=lambda c: c["cluster"].importance_score, reverse=True)
    selected = selected[: int(prefs.get("max_total_stories", 25))]

    story_blocks = []
    for item in selected[: int(prefs.get("max_top_stories", 10))]:
        cluster = item["cluster"]
        articles = item["articles"]
        publishers = ", ".join(sorted({a.publisher for a in articles})[:4])
        confidence = _cluster_confidence(cluster)
        story_blocks.append(
            f"### {cluster.title}\n"
            f"- Summary: {cluster.short_summary}\n"
            f"- Why it matters: {_why_it_matters(cluster.category)}\n"
            f"- Confidence: **{confidence}**\n"
            f"- Sources: {publishers}\n"
        )

    reddit_section = ""
    if prefs.get("include_reddit_pulse", True) and reddit_pulse:
        reddit_section = "## Reddit / Social Pulse\n\n"
        reddit_section += "_Among analyzed Reddit posts/comments — not representative public opinion._\n\n"
        for row in reddit_pulse[:8]:
            reddit_section += f"- r/{row['subreddit']}: {row['title']} (score {row['score']})\n"

    noise_section = ""
    if prefs.get("include_noise_filtered_section", True) and noise_filtered:
        noise_section = "## Noise Filtered Out\n\n" + "\n".join(f"- {n}" for n in noise_filtered[:10]) + "\n"

    title = brief_title(today)
    skeleton = (
        f"# {title}\n\n"
        f"## Executive Summary\n\n"
        f"_Evidence-based digest ({run_type}). Confidence labels reflect source coverage, not certainty._\n\n"
        + "\n".join(f"- {c['cluster'].title}" for c in selected[:8])
        + "\n\n## Top Stories\n\n"
        + "\n".join(story_blocks)
        + "\n\n"
        + _category_section("World", selected, "world")
        + _category_section("United States", selected, "us")
        + _category_section("Economy / Markets / Jobs", selected, "economy")
        + _category_section("AI / Technology", selected, ["ai", "technology"])
        + _category_section("War / Geopolitics", selected, ["geopolitics", "war"])
        + _category_section("Watchlist", selected, "watchlist")
        + reddit_section
        + noise_section
        + "## Sources Used\n\n"
        + _sources_list(selected)
    )

    provider = get_research_provider()
    try:
        polished = await llm_text(
            provider,
            system=(
                "You are Xyle News Desk. Rewrite the digest skeleton into a polished markdown brief. "
                "Keep all section headers. Do not invent sources or facts. Keep confidence labels. "
                "Phrase Reddit content as 'among analyzed posts'. Never claim absolute truth."
            ),
            user=skeleton,
            max_tokens=4096,
        )
        markdown = polished if len(polished) > 400 else skeleton
    except Exception:
        markdown = skeleton

    metadata = {
        "story_count": len(selected),
        "run_type": run_type,
        "categories": list({c["cluster"].category for c in selected}),
        "reddit_items": len(reddit_pulse),
    }
    return markdown, metadata


def _cluster_confidence(cluster) -> str:
    if cluster.evidence_strength_score >= 0.75 and cluster.source_quality_score >= 0.8:
        return "Likely true"
    if cluster.evidence_strength_score >= 0.55:
        return "Partially confirmed"
    if cluster.source_quality_score >= 0.7:
        return "Single-source / unverified"
    return "Single-source / unverified"


def _why_it_matters(category: str) -> str:
    return {
        "world": "Cross-border impact and diplomatic or humanitarian consequences.",
        "us": "Material U.S. policy, legal, or economic effects.",
        "economy": "Markets, jobs, rates, or household costs.",
        "technology": "Product, platform, or infrastructure shift.",
        "ai": "Model, chip, regulation, or labor-market implications.",
        "geopolitics": "Power balances, sanctions, or conflict risk.",
    }.get(category, "Potential downstream effects worth tracking.")


def _category_section(title: str, clusters: list[dict], categories: str | list[str]) -> str:
    cats = {categories} if isinstance(categories, str) else set(categories)
    rows = [c for c in clusters if c["cluster"].category in cats]
    if not rows:
        return ""
    body = "\n".join(f"- **{c['cluster'].title}** — {c['cluster'].short_summary[:180]}" for c in rows[:6])
    return f"## {title}\n\n{body}\n\n"


def _sources_list(clusters: list[dict]) -> str:
    urls: list[str] = []
    for item in clusters:
        for article in item["articles"][:2]:
            urls.append(f"- [{article.publisher}]({article.url})")
    return "\n".join(urls[:20]) or "- See individual story cards."
