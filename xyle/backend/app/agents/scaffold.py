"""Scaffolded agents — not fully implemented in MVP."""

from __future__ import annotations


class PlannerAgent:
    status = "scaffold"

    async def plan(self, task: str) -> dict:
        raise NotImplementedError("PlannerAgent scaffold only")


class ResearchAgent:
    status = "scaffold"

    async def research(self, query: str) -> dict:
        raise NotImplementedError("ResearchAgent scaffold only")


class CodeAgent:
    status = "scaffold"

    async def code(self, spec: str) -> dict:
        raise NotImplementedError("CodeAgent scaffold only")


class CriticAgent:
    status = "scaffold"

    async def critique(self, draft: str) -> dict:
        raise NotImplementedError("CriticAgent scaffold only")


class VerifierAgent:
    status = "scaffold"

    async def verify(self, answer: str, evidence: dict) -> dict:
        raise NotImplementedError("VerifierAgent scaffold only")


class MemoryAgent:
    status = "scaffold"

    async def summarize(self, messages: list[dict]) -> str:
        raise NotImplementedError("MemoryAgent scaffold only")
