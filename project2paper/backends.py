"""Agent execution backends.

RouterBackend picks the backend for each agent from its model spec ("provider:model"):
  * ApiBackend (api_backend.py): any provider reached with an API key or a connected account
    (OpenRouter, Anthropic, OpenAI, Gemini, custom endpoints), with locally executed tools
  * ClaudeBackend: an independent Claude Agent SDK session using the Claude Code login on this
    machine (fresh context, role-specific system prompt, restricted tool list), exactly as the
    Paper2Agent Methods describe
MockBackend dry-runs the scheduler, ledger and gates without model calls.
"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import AgentSpec

HANDOFF_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["succeeded", "failed", "blocked"],
                   "description": "succeeded only if every required output exists and your checks passed"},
        "summary": {"type": "string", "description": "3-8 sentence handoff for the coordinator and downstream agents"},
        "blockers": {"type": "array", "items": {"type": "string"},
                     "description": "external conditions (credentials, data, hardware) that retries cannot fix"},
        "outputs": {"type": "array", "items": {"type": "string"}, "description": "project-relative paths you produced"},
    },
    "required": ["status", "summary"],
}


@dataclass
class RunResult:
    status: str  # succeeded | failed | blocked
    summary: str
    session_id: str
    blockers: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    cost_usd: float | None = None
    turns: int | None = None
    error: str | None = None
    tokens_in: int = 0  # all input tokens, including cached ones
    tokens_out: int = 0
    provider: str = ""
    model: str = ""
    tokens_cache_read: int = 0
    tokens_cache_write: int = 0
    cost_est_usd: float | None = None  # tokens x list price, when the provider reports no cost


class Budget:
    """Run-wide spending cap, shared by every agent of a run (thread-safe enough: single event loop)."""

    def __init__(self, max_usd: float | None = None, max_tokens: int | None = None):
        self.max_usd, self.max_tokens = max_usd, max_tokens
        self.usd = 0.0
        self.tokens = 0
        self.unpriced_tokens = 0  # tokens from providers that do not report cost

    def add(self, tokens: int = 0, usd: float | None = None) -> None:
        self.tokens += int(tokens or 0)
        if usd is None:
            self.unpriced_tokens += int(tokens or 0)
        else:
            self.usd += float(usd)

    def exceeded(self) -> bool:
        return bool((self.max_usd is not None and self.usd >= self.max_usd)
                    or (self.max_tokens is not None and self.tokens >= self.max_tokens))

    def describe(self) -> str:
        parts = [f"${self.usd:.2f}" + (f" of ${self.max_usd:.2f}" if self.max_usd is not None else ""),
                 f"{self.tokens:,} tokens" + (f" of {self.max_tokens:,}" if self.max_tokens is not None else "")]
        if self.unpriced_tokens:
            parts.append(f"{self.unpriced_tokens:,} of those tokens have no reported price")
        return ", ".join(parts)


LIMIT = re.compile(r"hit your .{0,40}limit|usage limit|rate.?limit|quota|credit balance|insufficient credit|"
                   r"billing|too many requests", re.I)


def limit_reached(text: str, provider: str) -> "RunResult | None":
    """A provider usage or rate limit is not the agent's fault: pause the run instead of retrying into it."""
    if not text or not LIMIT.search(text):
        return None
    detail = re.sub(r"\s+", " ", text).strip()[-300:]
    return RunResult("blocked", f"{provider} has stopped accepting requests for now ({detail}). Wait for the limit "
                     f"to reset or add credit, then run the same command again: finished work is kept.",
                     f"limit-{uuid.uuid4()}", blockers=[f"{provider} usage or rate limit"], error=detail)


def _parse_handoff(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    for m in reversed(list(re.finditer(r"\{.*\}", text, flags=re.S))):
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict) and "status" in obj:
                return obj
        except json.JSONDecodeError:
            continue
    return None


class ClaudeBackend:
    name = "claude"

    def __init__(self, verbose: bool = False, budget: Budget | None = None):
        self.verbose = verbose
        self.budget = budget

    async def run(self, agent: AgentSpec, prompt: str, cwd: Path, log_path: Path,
                  add_dirs: list[str] | None = None, *, model: str | None = None,
                  env: dict[str, str] | None = None, **_) -> RunResult:
        try:
            res = await self._run(agent, prompt, cwd, log_path, add_dirs, model, env)
        except ImportError:
            return RunResult("blocked", "the Claude Code backend is not installed. Install it with "
                             "`pip install claude-agent-sdk`, or connect another provider with `project2paper login`.",
                             f"error-{uuid.uuid4()}", blockers=["claude-agent-sdk is not installed"])
        res.provider = res.provider or "claude-code"
        if res.model and (res.tokens_in or res.tokens_out):  # list-price equivalent, shown next to the reported cost
            from . import pricing
            price = await asyncio.to_thread(pricing.lookup, "claude-code", res.model)
            if price is not None:
                res.cost_est_usd = price.cost(max(0, res.tokens_in - res.tokens_cache_read - res.tokens_cache_write),
                                              res.tokens_cache_read, res.tokens_cache_write, res.tokens_out)
        if self.budget is not None:
            self.budget.add(res.tokens_in + res.tokens_out, res.cost_usd)
        return res

    async def _run(self, agent: AgentSpec, prompt: str, cwd: Path, log_path: Path,
                   add_dirs: list[str] | None, model: str | None,
                   env: dict[str, str] | None = None) -> RunResult:
        from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock,
                                      ToolUseBlock, query)

        opts: dict[str, Any] = dict(
            system_prompt=agent.system_prompt or None,
            allowed_tools=list(agent.tools),
            tools=list(agent.tools),
            cwd=str(cwd),
            permission_mode=agent.permission_mode,
            output_format={"type": "json_schema", "schema": HANDOFF_SCHEMA},
            setting_sources=[],  # do not inherit the host's CLAUDE.md/settings: reproducible roles
            add_dirs=add_dirs or [],
            # every attempt is a brand-new session with its own id; some hosts report the parent
            # session id from result messages, so the id we assign is the identity we record
            session_id=str(uuid.uuid4()),
        )
        model = (model if model is not None else (agent.model or "")).removeprefix("claude-code:")
        if model:
            opts["model"] = model
        if agent.max_turns:
            opts["max_turns"] = agent.max_turns
        if agent.max_budget_usd:
            opts["max_budget_usd"] = agent.max_budget_usd
        if agent.effort:
            opts["effort"] = agent.effort
        if agent.mcp_servers:
            opts["mcp_servers"] = agent.mcp_servers
            opts["allowed_tools"] += [f"mcp__{n}" for n in agent.mcp_servers]
        if agent.env or env:
            opts["env"] = {**(env or {}), **agent.env}

        log_path.parent.mkdir(parents=True, exist_ok=True)
        result: Any = None
        session_id = opts["session_id"]
        reported_session = ""
        with open(log_path, "a", encoding="utf-8") as log:
            try:
                async for msg in query(prompt=prompt, options=ClaudeAgentOptions(**opts)):
                    if isinstance(msg, AssistantMessage):
                        for b in msg.content:
                            if isinstance(b, TextBlock):
                                log.write(json.dumps({"type": "text", "text": b.text}) + "\n")
                                if self.verbose:
                                    print(f"    [{agent.name}] {b.text[:200]}")
                            elif isinstance(b, ToolUseBlock):
                                log.write(json.dumps({"type": "tool_use", "name": b.name, "input": b.input},
                                                     default=str) + "\n")
                                if self.verbose:
                                    print(f"    [{agent.name}] -> {b.name}")
                    elif isinstance(msg, ResultMessage):
                        result = msg
                        reported_session = msg.session_id
                        log.write(json.dumps({"type": "result", "subtype": msg.subtype, "is_error": msg.is_error,
                                              "session_id": session_id, "reported_session_id": reported_session,
                                              "cost_usd": msg.total_cost_usd, "turns": msg.num_turns,
                                              "result": msg.result, "structured": msg.structured_output},
                                             default=str) + "\n")
                    log.flush()
            except Exception as e:  # SDK/CLI failure is a failed attempt, not a crash
                log.write(json.dumps({"type": "error", "error": repr(e)}) + "\n")
                return limit_reached(str(e), "Claude Code") or RunResult(
                    "failed", f"agent session error: {e!r}", session_id or f"error-{uuid.uuid4()}", error=repr(e))

        if result is None:
            return RunResult("failed", "agent produced no result", session_id or f"none-{uuid.uuid4()}")
        handoff = result.structured_output if isinstance(result.structured_output, dict) else _parse_handoff(result.result)
        usage = getattr(result, "usage", None) or {}
        usage = usage if isinstance(usage, dict) else {}
        cread, cwrite = int(usage.get("cache_read_input_tokens") or 0), int(usage.get("cache_creation_input_tokens") or 0)
        tin = int(usage.get("input_tokens") or 0) + cread + cwrite
        tout = int(usage.get("output_tokens") or 0)
        common = dict(cost_usd=result.total_cost_usd, turns=result.num_turns, tokens_in=tin, tokens_out=tout,
                      tokens_cache_read=cread, tokens_cache_write=cwrite, provider="claude-code", model=model or "")
        if result.is_error or not handoff:
            limited = limit_reached(result.result or "", "Claude Code") if result.is_error else None
            if limited:
                return limited
            return RunResult("failed", (result.result or "")[-1500:] or f"session ended: {result.subtype}",
                             session_id, error=result.subtype, **common)
        return RunResult(handoff.get("status", "failed"), handoff.get("summary", ""), session_id,
                         blockers=list(handoff.get("blockers") or []), outputs=list(handoff.get("outputs") or []),
                         **common)


class RouterBackend:
    """Sends each agent to the provider named by its model spec (or the default provider)."""
    name = "auto"

    def __init__(self, verbose: bool = False, budget: Budget | None = None):
        from .api_backend import ApiBackend
        self.verbose = verbose
        self._budget = budget
        self.api = ApiBackend(verbose, budget)
        self.claude = ClaudeBackend(verbose, budget)

    @property
    def budget(self) -> Budget | None:
        return self._budget

    @budget.setter
    def budget(self, value: Budget | None) -> None:
        self._budget = self.api.budget = self.claude.budget = value

    def preflight(self, agents) -> dict[str, str]:
        """Resolve every LLM agent's provider and model before anything runs; raises AuthError."""
        from .auth import resolve_model
        plan = {}
        for a in agents:
            if a.kind == "shell":
                continue
            provider, model = resolve_model(a.model)
            plan[a.name] = f"{provider.name}:{model or 'default'}"
        return plan

    async def run(self, agent: AgentSpec, prompt: str, cwd: Path, log_path: Path,
                  add_dirs: list[str] | None = None, *, owns: list[str] | None = None,
                  env: dict[str, str] | None = None, **_) -> RunResult:
        from .auth import AuthError, resolve_model
        try:
            provider, model = resolve_model(agent.model)
        except AuthError as e:
            return RunResult("blocked", str(e), f"error-{uuid.uuid4()}", blockers=[str(e)])
        if provider.api == "claude-code":
            return await self.claude.run(agent, prompt, cwd, log_path, add_dirs, model=model, env=env)
        return await self.api.run(agent, prompt, cwd, log_path, add_dirs, provider=provider, model=model,
                                  owns=owns, env=env)


class MockBackend:
    """Writes each task's declared mock files (or placeholders) and reports success."""
    name = "mock"

    def __init__(self, fail: dict[str, int] | None = None, scenario: dict[str, Any] | None = None):
        self.fail = dict(fail or {})  # assignment -> number of attempts to fail first
        # assignment or task id -> {path: content} or callable(key) -> {path: content}
        self.scenario = dict(scenario or {})
        self.calls: list[str] = []

    async def run(self, agent: AgentSpec, prompt: str, cwd: Path, log_path: Path,
                  add_dirs: list[str] | None = None, *, files: dict[str, str] | None = None,
                  assignment: str = "") -> RunResult:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(prompt, encoding="utf-8")
        sid = f"mock-{uuid.uuid4()}"
        self.calls.append(assignment)
        base, _, rest = assignment.partition("[")
        extra = self.scenario.get(assignment, self.scenario.get(base))
        if callable(extra):
            extra = extra(rest.rstrip("]") or None)
        files = {**(files or {}), **(extra or {})}
        if self.fail.get(assignment, 0) > 0:
            self.fail[assignment] -= 1
            return RunResult("failed", "mock failure", sid)
        for rel, content in (files or {}).items():
            p = cwd / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return RunResult("succeeded", f"mock run of {agent.name}", sid, outputs=list(files or {}))
