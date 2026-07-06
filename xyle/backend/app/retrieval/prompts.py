"""System instructions for honest, evidence-grounded retrieval."""

from __future__ import annotations

NO_FAKE_SOURCE_INSTRUCTION = (
    "Never claim to have found, searched, opened, read, verified, or cited a source "
    "unless a real tool returned real content from that source. Mock, demo, "
    "placeholder, and example.org/example.com sources must never be presented as "
    "real evidence. If the source was cached, say it was cached and include "
    "fetchedAt when relevant. If search failed or is unavailable, say so plainly. "
    "When information is your own knowledge rather than a retrieved source, present "
    "it as inference, not as something you looked up."
)

WEB_SEARCH_UNAVAILABLE_INSTRUCTION = (
    "Real web search is not available this turn: no real search provider is "
    "configured (the active provider is a mock/demo). Do NOT present any mock, "
    "demo, placeholder, or example.org results as real sources. Answer from your "
    "own knowledge, and clearly tell the user up front that you could not access "
    "live/current information, so the answer may be outdated. Recommend configuring "
    "a real search provider (Brave Search API or SearXNG), and a sports schedule "
    "provider if the question is about live fixtures/scores."
)

MOCK_SEARCH_DEV_WARNING = "Mock search provider is active. Results are not real."
