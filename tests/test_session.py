"""Tests for multi-turn conversation history."""

from __future__ import annotations

from unittest.mock import MagicMock

from exile_ai.inference import _build_messages
from exile_ai.session import ChatSession


class TestBuildMessages:
    def test_single_turn(self) -> None:
        messages = _build_messages("hello", "system prompt", None)
        assert messages == [
            {"role": "system", "content": "system prompt"},
            {"role": "user", "content": "hello"},
        ]

    def test_includes_prior_history(self) -> None:
        history = [
            {"role": "user", "content": "generate code about x"},
            {"role": "assistant", "content": "here is code for x..."},
        ]
        messages = _build_messages("why does x have this code?", "system", history)
        assert len(messages) == 4
        assert messages[1]["content"] == "generate code about x"
        assert messages[2]["content"] == "here is code for x..."
        assert messages[3]["content"] == "why does x have this code?"


class TestChatSession:
    def test_accumulates_history(self) -> None:
        model = MagicMock()
        model.chat.side_effect = ["first reply", "second reply"]

        session = ChatSession(model=model, system_message="sys")
        assert session.send("first question") == "first reply"
        assert session.send("follow up") == "second reply"

        second_call = model.chat.call_args_list[1]
        assert second_call.kwargs["history"] == [
            {"role": "user", "content": "first question"},
            {"role": "assistant", "content": "first reply"},
        ]

    def test_clear_resets_history(self) -> None:
        model = MagicMock()
        model.chat.return_value = "reply"

        session = ChatSession(model=model, system_message="sys")
        session.send("hello")
        session.clear()
        session.send("after clear")

        assert model.chat.call_args_list[1].kwargs["history"] == []

    def test_trims_old_turns(self) -> None:
        model = MagicMock()
        model.chat.return_value = "ok"

        session = ChatSession(model=model, system_message="sys", max_turns=2)
        session.send("one")
        session.send("two")
        session.send("three")

        history = model.chat.call_args_list[2].kwargs["history"]
        assert len(history) == 2
        assert history[0]["content"] == "two"
