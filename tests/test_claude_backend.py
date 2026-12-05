"""ClaudeBackend option wiring and handoff parsing, with the SDK query() faked (no API calls)."""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

claude_agent_sdk = pytest.importorskip("claude_agent_sdk")  # optional: only for the Claude Code login
from claude_agent_sdk import ResultMessage  # noqa: E402

from project2paper.backends import ClaudeBackend  # noqa: E402
from project2paper.config import AgentSpec  # noqa: E402


def test_options_and_structured_handoff(monkeypatch, tmp_path):
    seen = {}

    async def fake_query(*, prompt, options):
        seen["options"] = options
        yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=3,
                            session_id="sess-123", total_cost_usd=0.42, result="done",
                            structured_output={"status": "succeeded", "summary": "built env", "outputs": ["a.txt"]})

    monkeypatch.setattr(claude_agent_sdk, "query", fake_query)
    agent = AgentSpec(name="env", role="environment", system_prompt="You build envs.", tools=["Read", "Bash"],
                      model="claude-sonnet-4-20250514", max_turns=40,
                      mcp_servers={"alphagenome": {"type": "http", "url": "https://example.org/mcp"}})
    res = asyncio.run(ClaudeBackend().run(agent, "do it", tmp_path, tmp_path / "log.jsonl"))
    opts = seen["options"]
    assert opts.system_prompt == "You build envs." and opts.model == "claude-sonnet-4-20250514"
    assert opts.cwd == str(tmp_path) and opts.max_turns == 40 and opts.setting_sources == []
    assert "mcp__alphagenome" in opts.allowed_tools and opts.output_format["type"] == "json_schema"
    # the engine assigns a fresh session id per attempt and records that, not the host-reported one
    assert res.session_id == opts.session_id and res.session_id != "sess-123"
    assert (res.status, res.cost_usd, res.outputs) == ("succeeded", 0.42, ["a.txt"])


def test_text_fallback_and_errors(monkeypatch, tmp_path):
    async def fake_query(*, prompt, options):
        yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1,
                            session_id="s2", result='All good.\n{"status": "blocked", "summary": "no API key",'
                                                    ' "blockers": ["ALPHAGENOME_API_KEY unset"]}')

    monkeypatch.setattr(claude_agent_sdk, "query", fake_query)
    res = asyncio.run(ClaudeBackend().run(AgentSpec(name="x", role="x"), "p", tmp_path, tmp_path / "l.jsonl"))
    assert res.status == "blocked" and res.blockers == ["ALPHAGENOME_API_KEY unset"]

    async def boom(*, prompt, options):
        raise RuntimeError("cli missing")
        yield  # pragma: no cover

    monkeypatch.setattr(claude_agent_sdk, "query", boom)
    res = asyncio.run(ClaudeBackend().run(AgentSpec(name="x", role="x"), "p", tmp_path, tmp_path / "l.jsonl"))
    assert res.status == "failed" and "cli missing" in res.summary

    async def limited(*, prompt, options):
        raise RuntimeError("Claude Code returned an error result: You've hit your 5-hour limit · resets 12:50pm")
        yield  # pragma: no cover

    monkeypatch.setattr(claude_agent_sdk, "query", limited)  # a usage limit pauses the run; it is not retried
    res = asyncio.run(ClaudeBackend().run(AgentSpec(name="x", role="x"), "p", tmp_path, tmp_path / "l.jsonl"))
    assert res.status == "blocked" and "resets 12:50pm" in res.summary and "run the same command again" in res.summary
