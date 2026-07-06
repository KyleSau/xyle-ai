from __future__ import annotations

from app.news.sources.base import RawArticle
from app.news.sources.reddit import fetch_reddit_posts
from app.news.sources.rss import fetch_rss_feed
from app.news.store import NewsStore, load_yaml


async def collect_articles(store: NewsStore | None = None) -> list[RawArticle]:
    store = store or NewsStore()
    articles: list[RawArticle] = []
    sources_cfg = load_yaml("news_sources.yaml").get("sources", [])
    for src in sources_cfg:
        if not src.get("enabled", True):
            continue
        store.upsert_source(
            {
                "name": src["name"],
                "type": src.get("type", "rss"),
                "url": src["url"],
                "enabled": True,
                "category": src.get("category", "general"),
                "credibility_tier": src.get("credibility_tier", 3),
                "country": src.get("country"),
                "language": src.get("language", "en"),
            }
        )
        if src.get("type") == "rss":
            articles.extend(
                fetch_rss_feed(
                    src["url"],
                    source_name=src["name"],
                    category=src.get("category", "general"),
                    credibility_tier=src.get("credibility_tier", 3),
                )
            )

    reddit_cfg = load_yaml("reddit_sources.yaml").get("subreddits", [])
    for sub in reddit_cfg:
        reddit_posts = await fetch_reddit_posts(sub["name"], config=sub)
        articles.extend(reddit_posts)
    return articles
