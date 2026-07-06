from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.chat.schema import ChatRequest


def test_chat_request_accepts_legacy_frontend_payload():
    req = ChatRequest.model_validate(
        {
            "sessionId": "abc-123",
            "messages": [
                {"id": "1", "role": "user", "content": "hello from legacy payload", "createdAt": "2026-01-01"},
            ],
            "model": "xyle-local",
            "provider": "exile-ai",
            "reasoningEffort": "medium",
            "toolsEnabled": True,
            "ragEnabled": True,
            "temperature": 0.7,
        }
    )
    assert req.message == "hello from legacy payload"
    assert req.reasoning_effort.value == "normal"
    assert req.tool_mode == "ask_before_tools"


def test_chat_request_requires_message():
    with pytest.raises(ValueError, match="message is required"):
        ChatRequest.model_validate({"sessionId": "x", "messages": []})
