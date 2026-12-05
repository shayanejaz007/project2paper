"""Provider-independent agent loop.

Runs one assignment as a fresh conversation against a model API, giving the model the local
tools in tools.py until it calls Finish. Two wire formats cover every supported provider:

  AnthropicConversation   Anthropic Messages API
  OpenAIConversation      OpenAI-compatible chat completions (OpenAI, OpenRouter, Gemini,
                          Ollama, vLLM, Groq, Together, ...)
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .auth import BUILTIN, Provider
from .config import AgentSpec
from .http import HttpError, request_json
from .tools import ToolOutput, Toolbox

ELIDED = "[output of an earlier step removed to save space; run the tool again if you need it]"


@dataclass
class Call:
    id: str
    name: str
    args: Any
    error: str | None = None  # set when the provider sent arguments that are not valid JSON


@dataclass
class Step:
    text: str = ""
    calls: list[Call] = field(default_factory=list)
    stop: str = "end"  # tool | end | length | refusal
    tokens_in: int = 0  # all input tokens, including cached ones
    tokens_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    cost_usd: float | None = None


def _max_output_tokens() -> int:
    return int(os.environ.get("PROJECT2PAPER_MAX_OUTPUT_TOKENS", "16000"))


def _context_chars() -> int:
    return int(os.environ.get("PROJECT2PAPER_CONTEXT_CHARS", "400000"))


# ----------------------------------------------------------------------------- Anthropic
class AnthropicConversation:
    def __init__(self, provider: Provider, model: str, system: str, tools: list[dict], prompt: str):
        self.p, self.model = provider, model
        self.system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        self.tools = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
                      for t in tools]
        self.messages: list[dict] = [{"role": "user", "content": [{"type": "text", "text": prompt}]}]

    def _user(self, blocks: list[dict]) -> None:
        if self.messages and self.messages[-1]["role"] == "user":
            self.messages[-1]["content"].extend(blocks)
        else:
            self.messages.append({"role": "user", "content": blocks})

    def note(self, text: str) -> None:
        self._user([{"type": "text", "text": text}])

    def step(self) -> Step:
        for m in self.messages:  # one moving cache breakpoint on the newest block
            for b in m["content"]:
                b.pop("cache_control", None)
        self.messages[-1]["content"][-1]["cache_control"] = {"type": "ephemeral"}
        data = request_json("POST", f"{self.p.base_url}/v1/messages",
                            {"x-api-key": self.p.api_key, "anthropic-version": "2023-06-01"},
                            {"model": self.model, "max_tokens": _max_output_tokens(), "system": self.system,
                             "tools": self.tools, "messages": self.messages})
        if data.get("type") == "error":
            raise HttpError(200, json.dumps(data), self.p.base_url)
        content = data.get("content") or []
        usage = data.get("usage") or {}
        cread, cwrite = int(usage.get("cache_read_input_tokens") or 0), int(usage.get("cache_creation_input_tokens") or 0)
        step = Step(
            text="".join(b.get("text", "") for b in content if b.get("type") == "text"),
            tokens_in=int(usage.get("input_tokens") or 0) + cread + cwrite, cache_read=cread, cache_write=cwrite,
            tokens_out=int(usage.get("output_tokens") or 0))
        reason = data.get("stop_reason")
        if reason == "max_tokens":
            step.stop = "length"
            content = [b for b in content if b.get("type") != "tool_use"]  # a cut-off call is unusable
        elif reason == "refusal":
            step.stop = "refusal"
        else:
            step.calls = [Call(b["id"], b["name"], b.get("input") or {}) for b in content
                          if b.get("type") == "tool_use"]
            step.stop = "tool" if step.calls else "end"
        if content:
            self.messages.append({"role": "assistant", "content": content})
        return step

    def add_results(self, results: list[tuple[Call, ToolOutput]]) -> None:
        blocks = []
        for call, out in results:
            inner: list[dict] = [{"type": "text", "text": out.text or "(no output)"}]
            if out.image:
                inner.append({"type": "image", "source": {"type": "base64", "media_type": out.image[0],
                                                          "data": base64.b64encode(out.image[1]).decode()}})
            blocks.append({"type": "tool_result", "tool_use_id": call.id, "content": inner,
                           "is_error": bool(out.is_error)})
        self._user(blocks)

    def compact(self, limit: int) -> None:
        def size() -> int:
            return sum(len(json.dumps(m)) for m in self.messages)
        for m in self.messages[1:-4]:
            if size() <= limit:
                return
            if m["role"] != "user":
                continue
            for b in m["content"]:
                if b.get("type") == "tool_result":
                    b["content"] = [{"type": "text", "text": ELIDED}]


# ----------------------------------------------------------------------------- OpenAI-compatible
class OpenAIConversation:
    def __init__(self, provider: Provider, model: str, system: str, tools: list[dict], prompt: str):
        self.p, self.model = provider, model
        self.tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                         "parameters": t["parameters"]}} for t in tools]
        self.messages: list[dict] = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]

    def note(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def step(self) -> Step:
        body: dict[str, Any] = {"model": self.model, "messages": self.messages, "tools": self.tools,
                                "tool_choice": "auto"}
        if self.p.name == "openrouter":
            body["usage"] = {"include": True}
        headers = {"Authorization": f"Bearer {self.p.api_key}"} if self.p.api_key else {}
        if self.p.name == "openrouter":
            headers["X-Title"] = "project2paper"
        data = request_json("POST", f"{self.p.base_url}/chat/completions", headers, body)
        if isinstance(data, dict) and data.get("error") and not data.get("choices"):
            raise HttpError(200, json.dumps(data), self.p.base_url)
        choices = data.get("choices") or []
        if not choices:
            raise HttpError(200, json.dumps(data)[:500], self.p.base_url)
        msg = choices[0].get("message") or {}
        usage = data.get("usage") or {}
        cost = usage.get("cost")
        details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
        step = Step(text=msg.get("content") if isinstance(msg.get("content"), str) else "",
                    tokens_in=int(usage.get("prompt_tokens") or 0), cache_read=int(details.get("cached_tokens") or 0),
                    tokens_out=int(usage.get("completion_tokens") or 0),
                    cost_usd=float(cost) if isinstance(cost, (int, float)) else None)
        raw_calls = msg.get("tool_calls") or []
        reason = choices[0].get("finish_reason")
        if reason == "length":
            step.stop, raw_calls = "length", []
        elif reason == "content_filter":
            step.stop, raw_calls = "refusal", []
        for tc in raw_calls:
            fn = tc.get("function") or {}
            call = Call(tc.get("id") or f"call_{uuid.uuid4().hex[:12]}", fn.get("name") or "", {})
            raw_args = fn.get("arguments")
            try:
                call.args = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or "{}")
            except ValueError as e:
                call.error = f"the tool arguments were not valid JSON ({e}); send the call again"
            tc["id"] = call.id
            step.calls.append(call)
        if step.calls:
            step.stop = "tool"
        # echo the assistant turn back as received: providers attach reasoning/signature fields to it
        echo = {"role": "assistant", "content": msg.get("content")}
        if raw_calls:
            echo["tool_calls"] = raw_calls
        for k in ("reasoning_details", "reasoning_content"):
            if msg.get(k):
                echo[k] = msg[k]
        if echo.get("content") or raw_calls:
            self.messages.append(echo)
        return step

    def add_results(self, results: list[tuple[Call, ToolOutput]]) -> None:
        images = []
        for call, out in results:
            self.messages.append({"role": "tool", "tool_call_id": call.id, "content": out.text or "(no output)"})
            if out.image:
                images.append((call, out))
        for call, out in images:  # tool messages are text-only in this format: attach images as a user turn
            url = f"data:{out.image[0]};base64,{base64.b64encode(out.image[1]).decode()}"
            self.messages.append({"role": "user", "content": [
                {"type": "text", "text": f"Image returned by {call.name} ({out.text}):"},
                {"type": "image_url", "image_url": {"url": url}}]})

    def compact(self, limit: int) -> None:
        def size() -> int:
            return sum(len(json.dumps(m)) for m in self.messages)
        for m in self.messages[2:-4]:
            if size() <= limit:
                return
            if m["role"] == "tool":
                m["content"] = ELIDED
            elif m["role"] == "user" and isinstance(m["content"], list):
                m["content"] = ELIDED


# ----------------------------------------------------------------------------- loop
ENVIRONMENT = """

## Operating environment
You are an autonomous agent working in the directory {cwd}. Use your tools to inspect files, run
commands and write your outputs: do the work yourself instead of describing it. Relative paths resolve
from that directory.{extra_dirs}
Write and Edit only accept the paths this assignment owns; put scratch files under tmp/.{unsupported}
When the work is finished and you have checked it, or you are blocked by something retries cannot fix,
call the Finish tool exactly once. That ends the session. Never stop without calling Finish."""


class ApiBackend:
    """Runs an agent through a provider's API with locally executed tools."""

    def __init__(self, verbose: bool = False, budget=None):
        self.verbose = verbose
        self.budget = budget

    async def run(self, agent: AgentSpec, prompt: str, cwd: Path, log_path: Path,
                  add_dirs: list[str] | None = None, *, provider: Provider, model: str,
                  owns: list[str] | None = None, env: dict[str, str] | None = None):
        from . import pricing
        from .backends import RunResult

        session = str(uuid.uuid4())
        price = await asyncio.to_thread(pricing.lookup, provider.name, model)
        # commands the agent runs must not see the provider credentials that happen to be in the environment
        hidden = {e: "" for spec in BUILTIN.values() for e in spec.get("env", []) if e not in agent.env}
        box = Toolbox(cwd, owns, list(agent.tools), env={**(env or {}), **agent.env}, drop_env=set(hidden))
        notes = ""
        if box.unsupported or agent.mcp_servers:
            missing = box.unsupported + [f"MCP server {n}" for n in agent.mcp_servers]
            notes = ("\nNot available in this session: " + ", ".join(missing) +
                     ". Use Bash and WebFetch instead where that helps.")
        extra = ("\nYou may also read: " + ", ".join(add_dirs) + ".") if add_dirs else ""
        system = (agent.system_prompt or "You are a careful, capable assistant.") + ENVIRONMENT.format(
            cwd=cwd, extra_dirs=extra, unsupported=notes)
        conv_cls = AnthropicConversation if provider.api == "anthropic" else OpenAIConversation
        conv = conv_cls(provider, model, system, box.specs(), prompt)

        log_path.parent.mkdir(parents=True, exist_ok=True)
        tin = tout = cread = cwrite = 0
        cost: float | None = None  # as reported by the provider
        est: float | None = None  # tokens x list price, for providers that report no cost
        turns = 0
        nudges = 0
        handoff: dict | None = None
        max_turns = agent.max_turns or 150

        def result(status: str, summary: str, **kw):
            return RunResult(status, summary, session, cost_usd=cost, turns=turns, tokens_in=tin,
                             tokens_out=tout, tokens_cache_read=cread, tokens_cache_write=cwrite,
                             cost_est_usd=est if cost is None else None, provider=provider.name, model=model, **kw)

        with open(log_path, "a", encoding="utf-8") as log:
            def emit(obj: dict) -> None:
                log.write(json.dumps(obj, default=str) + "\n")
                log.flush()

            emit({"type": "start", "session_id": session, "provider": provider.name, "model": model,
                  "agent": agent.name})
            while turns < max_turns:
                turns += 1
                try:
                    step: Step = await asyncio.to_thread(conv.step)
                except HttpError as e:
                    emit({"type": "error", "error": str(e)})
                    hint = ""
                    if e.status in (401, 403):
                        hint = f" Check the credential with `project2paper login {provider.name}`."
                    elif e.status == 404:
                        hint = f" Check the model id with `project2paper models {provider.name}`."
                    elif e.status == 402:
                        hint = " The account is out of credit."
                    elif e.status == 429:
                        hint = (" The provider is rate-limiting this key or its quota is used up. Wait, or raise the "
                                "limit, then run the same command again: finished work is kept.")
                    blocked = e.status in (401, 402, 403, 404, 429)
                    return result("blocked" if blocked else "failed",
                                  f"{provider.name} request failed: HTTP {e.status} {e.message()}.{hint}",
                                  error=str(e), blockers=[f"{provider.name}: HTTP {e.status}"] if blocked else [])
                except ConnectionError as e:
                    emit({"type": "error", "error": str(e)})
                    return result("failed", f"network error talking to {provider.name}: {e}", error=str(e))
                tin += step.tokens_in
                tout += step.tokens_out
                cread += step.cache_read
                cwrite += step.cache_write
                step_cost = step.cost_usd
                if step_cost is not None:
                    cost = (cost or 0.0) + step_cost
                elif price is not None:
                    step_cost = price.cost(max(0, step.tokens_in - step.cache_read - step.cache_write),
                                           step.cache_read, step.cache_write, step.tokens_out)
                    est = (est or 0.0) + step_cost
                if self.budget is not None:
                    self.budget.add(step.tokens_in + step.tokens_out, step_cost)
                if step.text:
                    emit({"type": "text", "text": step.text})
                    if self.verbose:
                        print(f"    [{agent.name}] {step.text[:200]}")

                if step.stop == "refusal":
                    return result("failed", "the model declined to continue: " + step.text[:800])
                if step.stop == "length":
                    conv.note("Your last message was cut off by the output limit, so nothing in it was run. "
                              "Continue, and write large files in several smaller Write/Edit calls.")
                    continue
                if not step.calls:
                    nudges += 1
                    if nudges > 2:
                        return result("failed", "the agent stopped without calling Finish: " + step.text[-800:])
                    conv.note("You have not called Finish. Continue the work with your tools, or call Finish "
                              "with your status and summary if you are done or blocked.")
                    continue

                results: list[tuple[Call, ToolOutput]] = []
                for call in step.calls:
                    emit({"type": "tool_use", "name": call.name, "input": call.args})
                    if self.verbose:
                        print(f"    [{agent.name}] -> {call.name}")
                    if call.error:
                        out = ToolOutput(call.error, True)
                    elif call.name == "Finish":
                        args = call.args if isinstance(call.args, dict) else {}
                        if args.get("status") in ("succeeded", "failed", "blocked") and args.get("summary"):
                            handoff = args
                            out = ToolOutput("handoff recorded")
                        else:
                            out = ToolOutput("Finish needs status (succeeded, failed or blocked) and summary", True)
                    else:
                        out = await asyncio.to_thread(box.call, call.name, call.args)
                    emit({"type": "tool_result", "name": call.name, "is_error": out.is_error,
                          "text": out.text[:4000]})
                    results.append((call, out))
                conv.add_results(results)
                if handoff:
                    break
                if self.budget is not None and self.budget.exceeded():
                    return result("blocked", "the run budget was reached during this assignment "
                                  f"({self.budget.describe()})", blockers=["run budget reached"])
                spent = cost if cost is not None else est
                if agent.max_budget_usd and spent is not None and spent > agent.max_budget_usd:
                    return result("failed", f"agent budget of ${agent.max_budget_usd} exceeded")
                conv.compact(_context_chars())

            emit({"type": "result", "session_id": session, "turns": turns, "tokens_in": tin, "tokens_out": tout,
                  "cost_usd": cost, "handoff": handoff})
        if not handoff:
            return result("failed", f"the agent used all {max_turns} turns without finishing")
        as_list = lambda v: [str(x) for x in v] if isinstance(v, list) else []  # noqa: E731
        return result(handoff["status"], str(handoff.get("summary", "")),
                      blockers=as_list(handoff.get("blockers")), outputs=as_list(handoff.get("outputs")))
