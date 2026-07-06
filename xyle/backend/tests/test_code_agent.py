from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from app.code_agent.commands import CommandRunResult, is_command_allowed, run_command
from app.code_agent.detector import should_use_code_agent
from app.code_agent.engine import BuildVerifiedCodeAgent
from app.code_agent.validator import discover_validation_commands
from app.reasoning_effort import ReasoningEffort


class FakeProvider:
    name = "fake"
    responses: list[str] = []

    async def chat(self, messages, **kwargs):
        if self.responses:
            return self.responses.pop(0)
        return '{"patches":[]}'


@pytest.fixture
def node_project(tmp_path):
    (tmp_path / "package.json").write_text(
        json.dumps({"scripts": {"typecheck": "tsc --noEmit", "test": "jest"}}),
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture
def empty_project(tmp_path):
    (tmp_path / "README.md").write_text("# Empty project\n", encoding="utf-8")
    return tmp_path


class TestValidationDiscovery:
    def test_inspects_package_json_before_npm_commands(self, node_project):
        commands, project_type, inspected = discover_validation_commands(node_project)
        assert "package.json" in inspected
        assert any("npm run typecheck" in cmd for cmd in commands)
        assert project_type == "node"

    def test_does_not_invent_package_scripts(self, node_project):
        commands, _, _ = discover_validation_commands(node_project)
        assert "npm run build" not in commands
        assert "npm run fake" not in commands
        assert all("fake" not in cmd for cmd in commands)


class TestCommandAllowlist:
    def test_blocks_install_commands(self):
        allowed, reason = is_command_allowed("npm install lodash")
        assert allowed is False
        assert reason

    def test_allows_typecheck(self):
        allowed, _ = is_command_allowed("npm run typecheck")
        assert allowed is True


class TestBuildVerifiedCodeAgent:
    @pytest.mark.asyncio
    async def test_blocked_when_no_validation_commands(self, empty_project):
        agent = BuildVerifiedCodeAgent(provider=FakeProvider(), workspace_root=empty_project, max_retries=1)
        result = await agent.run("Implement a new API endpoint in Python")
        assert result.status == "blocked"
        assert result.state == "blocked"
        assert "validation" in result.summary.lower()
        assert result.commands_run == []

    @pytest.mark.asyncio
    async def test_does_not_claim_tests_passed_without_command_output(self, node_project):
        provider = FakeProvider()
        provider.responses = ['{"patches":[{"path":"src/index.ts","old":"","new":"export const ok = true;\\n"}]}']
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=0)

        fail_run = CommandRunResult("npm run typecheck", True, 1, "", "error TS2304: Cannot find name 'x'")
        with patch("app.code_agent.engine.run_command", return_value=fail_run):
            result = await agent.run("Fix the TypeScript error in the component")

        assert result.status == "failed"
        assert result.validation_results
        assert result.validation_results[0]["passed"] is False
        assert "PASS" not in result.summary or "did not pass" in result.summary.lower()

    @pytest.mark.asyncio
    async def test_retries_after_typescript_compile_error(self, node_project):
        provider = FakeProvider()
        provider.responses = [
            '{"patches":[{"path":"src/index.ts","old":"","new":"const broken = x;\\n"}]}',
            '{"patches":[{"path":"src/index.ts","old":"const broken = x;","new":"const ok = true;\\n"}]}',
        ]
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=2)
        calls = {"n": 0}

        def fake_run(command, cwd, timeout=120):
            calls["n"] += 1
            if calls["n"] == 1:
                return CommandRunResult(command, True, 1, "", "error TS2304: Cannot find name 'x'")
            return CommandRunResult(command, True, 0, "OK", "")

        with patch("app.code_agent.engine.run_command", side_effect=fake_run):
            result = await agent.run("Fix the TypeScript compile error")

        assert result.status == "passed"
        assert result.retry_count >= 1
        assert result.commands_run

    @pytest.mark.asyncio
    async def test_stops_after_max_retries(self, node_project):
        provider = FakeProvider()
        provider.responses = ['{"patches":[{"path":"src/index.ts","old":"","new":"bad\\n"}]}'] * 5
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=2)

        fail_run = CommandRunResult("npm run typecheck", True, 1, "", "error TS9999: still broken")
        with patch("app.code_agent.engine.run_command", return_value=fail_run):
            result = await agent.run("Fix the TypeScript error")

        assert result.status == "failed"
        assert result.retry_count == 2
        assert result.remaining_errors

    @pytest.mark.asyncio
    async def test_records_files_changed_and_commands_run(self, node_project):
        provider = FakeProvider()
        provider.responses = ['{"patches":[{"path":"src/app.ts","old":"","new":"export {};\\n"}]}']
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=0)

        ok_run = CommandRunResult("npm run typecheck", True, 0, "OK", "")
        with patch("app.code_agent.engine.run_command", return_value=ok_run):
            result = await agent.run("Add a TypeScript module")

        assert "src/app.ts" in result.files_changed
        assert "npm run typecheck" in result.commands_run

    @pytest.mark.asyncio
    async def test_summary_includes_real_validation_results(self, node_project):
        provider = FakeProvider()
        provider.responses = ['{"patches":[{"path":"src/app.ts","old":"","new":"export {};\\n"}]}']
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=0)

        ok_run = CommandRunResult("npm run typecheck", True, 0, "tsc ok", "")
        with patch("app.code_agent.engine.run_command", return_value=ok_run):
            result = await agent.run("Implement a React component")

        assert "npm run typecheck: PASS" in result.summary
        assert result.validation_results[0]["passed"] is True

    @pytest.mark.asyncio
    async def test_uses_error_output_in_next_patch_prompt(self, node_project):
        provider = FakeProvider()
        provider.responses = [
            '{"patches":[{"path":"src/index.ts","old":"","new":"bad\\n"}]}',
            '{"patches":[{"path":"src/index.ts","old":"bad","new":"fixed\\n"}]}',
        ]
        seen_errors: list[str] = []

        async def capture_chat(messages, **kwargs):
            user = messages[-1]["content"]
            if "Validation errors:" in user:
                seen_errors.append(user)
            return provider.responses.pop(0)

        provider.chat = capture_chat  # type: ignore[method-assign]
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=1)
        calls = {"n": 0}

        def fake_run(command, cwd, timeout=120):
            calls["n"] += 1
            if calls["n"] == 1:
                return CommandRunResult(command, True, 1, "", "error TS2304: Cannot find name 'missingVar'")
            return CommandRunResult(command, True, 0, "OK", "")

        with patch("app.code_agent.engine.run_command", side_effect=fake_run):
            await agent.run("Fix the bug in the TypeScript module")

        assert seen_errors
        assert "missingVar" in seen_errors[-1]


class TestPatchJsonParsing:
    def test_parses_plain_json(self):
        data = BuildVerifiedCodeAgent._parse_patch_json('{"patches":[{"path":"a.py","new":"x=1"}]}')
        assert data and data["patches"][0]["path"] == "a.py"

    def test_strips_markdown_fences(self):
        text = '```json\n{"patches":[{"path":"a.py","new":"x=1"}]}\n```'
        data = BuildVerifiedCodeAgent._parse_patch_json(text)
        assert data and data["patches"][0]["path"] == "a.py"

    def test_strips_think_blocks(self):
        text = '<think>let me reason { about } this</think>\n{"patches":[{"path":"a.py","new":"x=1"}]}'
        data = BuildVerifiedCodeAgent._parse_patch_json(text)
        assert data and data["patches"][0]["path"] == "a.py"

    def test_handles_code_with_quotes_and_newlines(self):
        payload = json.dumps(
            {"patches": [{"path": "greet.py", "new": 'def g(n):\n    print(f"Hi, {n}!")\n'}]}
        )
        data = BuildVerifiedCodeAgent._parse_patch_json(payload)
        assert data and 'print(f"Hi' in data["patches"][0]["new"]

    def test_returns_none_for_prose(self):
        assert BuildVerifiedCodeAgent._parse_patch_json("Sorry, I cannot do that.") is None


class TestNoPatchDiagnostics:
    @pytest.mark.asyncio
    async def test_specific_diagnostic_when_model_returns_prose(self, node_project):
        provider = FakeProvider()
        provider.responses = ["I think you should add a function.", "Still just prose here."]
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=1)
        result = await agent.run("Add a helper function")
        assert result.status == "failed"
        assert result.remaining_errors
        # Diagnostic must be specific, not the old generic string.
        assert any("not valid patch JSON" in e for e in result.remaining_errors)

    @pytest.mark.asyncio
    async def test_diagnostic_when_model_returns_empty(self, node_project):
        provider = FakeProvider()
        provider.responses = ["", ""]
        agent = BuildVerifiedCodeAgent(provider=provider, workspace_root=node_project, max_retries=1)
        result = await agent.run("Add a helper function")
        assert result.status == "failed"
        assert any("empty response" in e for e in result.remaining_errors)


class TestDetector:
    def test_skips_fast_effort(self):
        assert should_use_code_agent("Implement a React component", ReasoningEffort.FAST) is False

    def test_uses_for_code_tasks(self):
        assert should_use_code_agent("Implement a React component with tests", ReasoningEffort.DEEP) is True
