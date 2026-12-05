"""Provider login, credential store, and the provider-independent agent loop.

No real provider is contacted: a local HTTP server plays the Anthropic Messages API, an
OpenAI-compatible chat API, the model lists, and OpenRouter's key-exchange endpoint.
"""
import asyncio
import json
import stat
import sys
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from project2paper import auth, estimate, http, pricing  # noqa: E402
from project2paper.backends import Budget, RouterBackend  # noqa: E402
from project2paper.cli import main  # noqa: E402
from project2paper.config import AgentSpec, load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402


class Fake:
    """Scripted provider. `script` is a list of responses (dict, or (status, dict)) served in order."""

    def __init__(self):
        self.script: list = []
        self.requests: list[dict] = []
        self.models = ["small-model", "big-model", "vendor/other:free"]
        self.pricing: dict[str, dict] = {}  # extra catalogue entries: id -> OpenRouter-style pricing
        fake = self

        class H(BaseHTTPRequestHandler):
            def _send(self, status, obj, headers=None):
                raw = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):  # noqa: N802
                key = self.headers.get("x-api-key") or self.headers.get("Authorization", "").removeprefix("Bearer ")
                if self.path.split("?")[0].endswith("/models"):
                    if key == "bad":
                        return self._send(401, {"error": {"message": "invalid key"}})
                    return self._send(200, {"data": [{"id": m} for m in fake.models] +
                                            [{"id": i, "pricing": pr} for i, pr in fake.pricing.items()]})
                self._send(404, {"error": {"message": "not found"}})

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
                fake.requests.append({"path": self.path, "body": body, "headers": {k.lower(): v for k, v in self.headers.items()}})
                if self.path.endswith("/auth/keys"):
                    if body.get("code") == "good-code" and body.get("code_verifier"):
                        return self._send(200, {"key": "sk-or-from-oauth"})
                    return self._send(403, {"error": {"message": "Invalid code or code_verifier"}})
                item = fake.script.pop(0) if fake.script else {"error": {"message": "script exhausted"}}
                status, obj = item if isinstance(item, tuple) else (200, item)
                self._send(status, obj, {"retry-after": "0"} if status == 429 else None)

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture()
def fake(tmp_path, monkeypatch):
    f = Fake()
    monkeypatch.setenv("PROJECT2PAPER_HOME", str(tmp_path / "home"))
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY",
              "PROJECT2PAPER_PROVIDER", "PROJECT2PAPER_BACKEND"):
        monkeypatch.delenv(k, raising=False)
    for name in ("ANTHROPIC", "OPENAI", "GOOGLE", "OPENROUTER"):
        monkeypatch.setenv(f"PROJECT2PAPER_{name}_BASE_URL", f.url)
    monkeypatch.setattr(http, "_delay", lambda *a: 0)
    monkeypatch.setattr(auth, "claude_code_available", lambda: False)
    pricing.reset()
    yield f
    pricing.reset()
    f.close()


# ----------------------------------------------------------------------------- credentials
def test_store_env_precedence_and_model_resolution(fake, monkeypatch):
    with pytest.raises(auth.AuthError, match="project2paper login"):
        auth.default_provider()
    auth.save_provider("openai", api_key="sk-stored-openai-key-123456", default_model="small-model")
    if sys.platform != "win32":  # Windows has no POSIX modes; the file is protected by the profile's ACL
        mode = stat.S_IMODE((auth.home() / "credentials.json").stat().st_mode)
        assert mode == 0o600
    p, model = auth.resolve_model("")
    assert (p.name, model, p.source) == ("openai", "small-model", "stored")
    assert "sk-stored-openai-key-123456" not in p.masked_key

    monkeypatch.setenv("OPENAI_API_KEY", "sk-from-env")  # environment wins over the stored key
    assert auth.get_provider("openai").api_key == "sk-from-env"

    auth.save_provider("anthropic", api_key="sk-ant-x", default_model="big-model")
    assert auth.default_provider().name == "openai"  # first login stays the default
    # provider prefix only splits on known provider names; model ids may contain ':'
    assert auth.resolve_model("anthropic:")[1] == "big-model"
    assert auth.resolve_model("anthropic:claude-x")[0].name == "anthropic"
    assert auth.resolve_model("vendor/other:free") == (auth.get_provider("openai"), "vendor/other:free")
    with pytest.raises(auth.AuthError, match="project2paper login google"):
        auth.resolve_model("google:gemini-x")
    auth.set_default("anthropic")
    assert auth.default_provider().name == "anthropic"
    assert auth.remove_provider("anthropic") and auth.load_store()["default_provider"] == ""


def test_login_commands(fake, capsys):
    with pytest.raises(SystemExit, match="rejected the key"):
        main(["login", "openai", "--key", "bad"])
    assert auth.get_provider("openai") is None  # nothing saved on failure

    main(["login", "openai", "--key", "sk-good", "--model", "small-model"])
    assert auth.resolve_model("")[1] == "small-model"
    with pytest.raises(SystemExit, match="Similar ids: small-model"):
        main(["login", "openai", "--model", "small"])
    main(["login", "openai", "--model", "big-model"])  # change model without re-entering the key
    assert auth.get_provider("openai").default_model == "big-model"

    main(["login", "custom", "--name", "local", "--base-url", fake.url, "--model", "small-model"])
    assert auth.resolve_model("local:")[0].base_url == fake.url
    main(["login", "--default", "local"])
    assert auth.default_provider().name == "local"
    capsys.readouterr()
    main(["auth"])
    out = capsys.readouterr().out
    assert "* local" in out and "sk-good" not in out
    main(["models", "openai", "--filter", "big"])
    assert "* big-model" in capsys.readouterr().out
    main(["logout", "openai"])
    assert auth.get_provider("openai") is None


def test_openrouter_connect_account(fake):
    seen = {}

    def browser(url):  # plays the user approving access in the browser
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        seen.update({k: v[0] for k, v in q.items()})
        cb = f"{q['callback_url'][0]}?code=good-code&state={q['state'][0]}"
        threading.Thread(target=lambda: urllib.request.urlopen(cb).read(), daemon=True).start()
        return True

    key = auth.openrouter_browser_login(browser, timeout=10, announce=lambda *_: None)
    assert key == "sk-or-from-oauth"
    assert seen["code_challenge_method"] == "S256" and seen["callback_url"].startswith("http://localhost:")
    exchange = fake.requests[-1]["body"]
    assert exchange["code_challenge_method"] == "S256" and len(exchange["code_verifier"]) >= 43

    def wrong_state(url):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        cb = f"{q['callback_url'][0]}?code=good-code&state=forged"
        threading.Thread(target=lambda: urllib.request.urlopen(cb).read(), daemon=True).start()
        return True

    with pytest.raises(auth.AuthError, match="unexpected state"):
        auth.openrouter_browser_login(wrong_state, timeout=10, announce=lambda *_: None)

    url, verifier = auth.openrouter_headless_start()  # paste-the-code flow
    assert "callback_url" not in url and auth.openrouter_exchange("good-code", verifier) == "sk-or-from-oauth"
    with pytest.raises(auth.AuthError, match="did not accept the code"):
        auth.openrouter_exchange("expired", verifier)


# ----------------------------------------------------------------------------- agent loop
def _agent(model):
    return AgentSpec(name="worker", role="implementer", system_prompt="You write files.", model=model,
                     tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch"])


def test_anthropic_loop_tools_ownership_and_nudge(fake, tmp_path):
    auth.save_provider("anthropic", api_key="sk-ant-test", default_model="big-model")
    tu = lambda i, name, inp: {"type": "tool_use", "id": i, "name": name, "input": inp}  # noqa: E731
    usage = {"input_tokens": 100, "cache_read_input_tokens": 50, "output_tokens": 20}
    fake.script = [
        {"content": [{"type": "text", "text": "Writing."}, tu("t1", "Write", {"file_path": "out/a.txt", "content": "hi\n"}),
                     tu("t2", "Write", {"file_path": "elsewhere/b.txt", "content": "x"}),
                     tu("t3", "Write", {"file_path": "tmp/scratch.txt", "content": "ok"})],
         "stop_reason": "tool_use", "usage": usage},
        {"content": [tu("t4", "Bash", {"command": "cat out/a.txt && exit 3"}),
                     tu("t5", "Edit", {"file_path": "out/a.txt", "old_string": "hi", "new_string": "hello"})],
         "stop_reason": "tool_use", "usage": usage},
        {"content": [{"type": "text", "text": "All done."}], "stop_reason": "end_turn", "usage": usage},
        {"content": [tu("t6", "Write", {"file_path": "out/big.txt", "content": "cut"})], "stop_reason": "max_tokens",
         "usage": usage},
        {"content": [tu("t7", "Finish", {"status": "succeeded", "summary": "wrote a.txt", "outputs": ["out/a.txt"]})],
         "stop_reason": "tool_use", "usage": usage},
    ]
    proj = tmp_path / "proj"
    proj.mkdir()
    budget = Budget()
    res = asyncio.run(RouterBackend(budget=budget).run(_agent("anthropic:big-model"), "do it", proj,
                                                       proj / "log.jsonl", owns=["out"]))
    assert (res.status, res.summary, res.outputs) == ("succeeded", "wrote a.txt", ["out/a.txt"])
    assert (proj / "out/a.txt").read_text(encoding="utf-8") == "hello\n" and (proj / "tmp/scratch.txt").exists()
    assert not (proj / "elsewhere").exists() and not (proj / "out/big.txt").exists()
    assert (res.provider, res.model, res.turns) == ("anthropic", "big-model", 5)
    assert res.tokens_in == 5 * 150 and res.tokens_out == 100 and budget.tokens == 850

    first, second, third, fourth, fifth = (r["body"] for r in fake.requests)
    assert fake.requests[0]["headers"]["x-api-key"] == "sk-ant-test"
    assert [t["name"] for t in first["tools"]] == ["Read", "Write", "Edit", "Bash", "Glob", "Grep", "Finish"]
    assert "WebSearch" in first["system"][0]["text"] and "tmp/" in first["system"][0]["text"]
    results = {b["tool_use_id"]: b for b in second["messages"][-1]["content"]}
    assert results["t2"]["is_error"] and "owns" in results["t2"]["content"][0]["text"]
    assert not results["t1"]["is_error"] and not results["t3"]["is_error"]
    bash = {b["tool_use_id"]: b for b in third["messages"][-1]["content"]}["t4"]
    assert bash["is_error"] and "hi" in bash["content"][0]["text"] and "[exit 3]" in bash["content"][0]["text"]
    assert "not called Finish" in fourth["messages"][-1]["content"][-1]["text"]
    assert "cut off" in fifth["messages"][-1]["content"][-1]["text"]
    # exactly one moving cache breakpoint in the conversation
    marks = [b for m in fifth["messages"] for b in m["content"] if "cache_control" in b]
    assert len(marks) == 1 and marks[0] is fifth["messages"][-1]["content"][-1]


def test_openai_compatible_loop_retry_images_and_bad_json(fake, tmp_path):
    auth.save_provider("openrouter", api_key="sk-or-test", default_model="vendor/other:free")
    proj = tmp_path / "proj"
    proj.mkdir()
    png = (b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    (proj / "fig.png").write_bytes(png)
    call = lambda i, name, args: {"id": i, "type": "function",  # noqa: E731
                                  "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)}}
    msg = lambda calls, cost=0.01: {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": calls},  # noqa: E731
                                                 "finish_reason": "tool_calls"}],
                                    "usage": {"prompt_tokens": 40, "completion_tokens": 10, "cost": cost}}
    fake.script = [
        (429, {"error": {"message": "slow down"}}),
        msg([call("c1", "Read", {"file_path": "fig.png"}), call("c2", "Write", '{"file_path": "out.txt", ')]),
        msg([call("c3", "Write", {"file_path": "out.txt", "content": "seen"})]),
        msg([call("c4", "Finish", {"status": "succeeded", "summary": "looked at the figure"})]),
    ]
    res = asyncio.run(RouterBackend().run(_agent(""), "look", proj, proj / "log.jsonl"))
    assert res.status == "succeeded" and (proj / "out.txt").read_text(encoding="utf-8") == "seen"
    assert (res.provider, res.model) == ("openrouter", "vendor/other:free")
    assert res.cost_usd == pytest.approx(0.03) and res.tokens_in == 120
    second = fake.requests[2]["body"]  # request after the first tool round (index 0 was the 429)
    assert fake.requests[1]["headers"]["authorization"] == "Bearer sk-or-test"
    tool_msgs = [m for m in second["messages"] if m["role"] == "tool"]
    assert "not valid JSON" in tool_msgs[1]["content"]
    image = second["messages"][-1]["content"][1]["image_url"]["url"]
    assert image.startswith("data:image/png;base64,")
    assert second["messages"][2]["tool_calls"][0]["id"] == "c1"  # assistant turn echoed back


def test_interactive_login_and_key_hidden_from_agent_commands(fake, tmp_path, monkeypatch, capsys):
    from project2paper import login_cli
    answers = iter(["2", "big"])  # menu choice 2 = Anthropic API key; then search text for the default model
    monkeypatch.setattr(login_cli, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(login_cli.getpass, "getpass", lambda prompt="": "sk-ant-typed")
    main(["login"])
    p, model = auth.resolve_model("")
    assert (p.name, p.api_key, model) == ("anthropic", "sk-ant-typed", "big-model")
    assert "sk-ant-typed" not in capsys.readouterr().out

    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-in-env")
    monkeypatch.setenv("P2P_visible", "yes")
    tu = lambda i, name, inp: {"type": "tool_use", "id": i, "name": name, "input": inp}  # noqa: E731
    fake.script = [
        {"content": [tu("a", "Bash", {"command": "echo key=[$OPENAI_API_KEY] var=[$P2P_topic]"})], "stop_reason": "tool_use"},
        {"content": [tu("b", "Finish", {"status": "succeeded", "summary": "ok"})], "stop_reason": "tool_use"}]
    res = asyncio.run(RouterBackend().run(_agent(""), "x", tmp_path, tmp_path / "l.jsonl", env={"P2P_topic": "t1"}))
    assert res.status == "succeeded"
    out = fake.requests[-1]["body"]["messages"][-1]["content"][0]["content"][0]["text"]
    assert "key=[] var=[t1]" in out


def test_provider_errors_block_without_retrying(fake, tmp_path):
    auth.save_provider("openai", api_key="sk-x", default_model="small-model")
    fake.script = [(401, {"error": {"message": "Incorrect API key"}})]
    res = asyncio.run(RouterBackend().run(_agent(""), "x", tmp_path, tmp_path / "l.jsonl"))
    assert res.status == "blocked" and "project2paper login openai" in res.summary
    res = asyncio.run(RouterBackend().run(_agent("google:gemini"), "x", tmp_path, tmp_path / "l.jsonl"))
    assert res.status == "blocked" and "project2paper login google" in res.summary
    fake.script = [(429, {"error": {"message": "quota exceeded"}})] * 6  # still limited after every retry
    res = asyncio.run(RouterBackend().run(_agent(""), "x", tmp_path, tmp_path / "l.jsonl"))
    assert res.status == "blocked" and "run the same command again" in res.summary and fake.script == []


WORKFLOW = """
name: two_steps
agents:
  a: {role: writer, model: "${model}", tools: [Write]}
  b: {role: checker, model: "other:small-model", tools: [Write]}
vars: {model: ""}
stages:
  - id: one
    tasks: [{id: first, agent: a, owns: [a.txt], expects: [a.txt], prompt: "write a.txt"}]
  - id: two
    tasks: [{id: second, agent: b, owns: [b.txt], expects: [b.txt], prompt: "write b.txt"}]
"""


def _finish_after_write(path):
    tc = lambda i, n, a: {"id": i, "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}  # noqa: E731
    wrap = lambda calls: {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": calls},  # noqa: E731
                                       "finish_reason": "tool_calls"}],
                          "usage": {"prompt_tokens": 600, "completion_tokens": 100}}
    return [wrap([tc("w", "Write", {"file_path": path, "content": "x"})]),
            wrap([tc("f", "Finish", {"status": "succeeded", "summary": "done"})])]


def test_mixed_providers_per_agent_and_run_budget(fake, tmp_path):
    auth.save_provider("openai", api_key="sk-a", default_model="big-model")
    auth.save_provider("other", api_key="", base_url=fake.url, api="openai")
    wf_file = tmp_path / "wf.yaml"
    wf_file.write_text(WORKFLOW, encoding="utf-8")

    proj = tmp_path / "ok"
    wf = load_workflow(wf_file, project_root=proj)
    fake.script = _finish_after_write("a.txt") + _finish_after_write("b.txt")
    backend = RouterBackend()
    assert backend.preflight(wf.agents.values()) == {"a": "openai:big-model", "b": "other:small-model"}
    eng = Engine(wf, backend, proj, log=lambda *a: None)
    assert asyncio.run(eng.run())
    assert [r["body"]["model"] for r in fake.requests] == ["big-model"] * 2 + ["small-model"] * 2
    runs = json.loads((proj / "reports/agent-runs.json").read_text(encoding="utf-8"))["other_runs"]
    assert [(r["provider"], r["model"], r["tokens_in"]) for r in runs] == [("openai", "big-model", 1200),
                                                                           ("other", "small-model", 1200)]

    proj = tmp_path / "capped"  # a token cap stops the run before the second agent starts
    wf = load_workflow(wf_file, project_root=proj)
    fake.script = _finish_after_write("a.txt") + _finish_after_write("b.txt")
    eng = Engine(wf, RouterBackend(), proj, log=lambda *a: None, budget=Budget(max_tokens=1000))
    assert not asyncio.run(eng.run())
    assert (proj / "a.txt").exists() and not (proj / "b.txt").exists() and len(fake.script) == 2


# ----------------------------------------------------------------------------- prices and estimates
def test_prices_from_catalogue_and_user_overrides(fake, capsys):
    fake.pricing = {
        "anthropic/claude-x-1": {"prompt": "0.000003", "completion": "0.000015", "input_cache_read": "0.0000003",
                                 "input_cache_write": "0.00000375"},
        "openai/gpt-y": {"prompt": "0.000002", "completion": "0.000008"},
        "otherlab/gpt-y": {"prompt": "0.000001", "completion": "0.000001"},
        "freebie/model": {"prompt": "0", "completion": "0"},
    }
    p = pricing.lookup("anthropic", "claude-x-1-20260101")  # dated snapshot -> family price
    assert (p.input, p.output, p.cache_read) == (3e-6, 15e-6, 3e-7) and "anthropic/claude-x-1" in p.source
    assert pricing.lookup("claude-code", "claude-x-1").input == 3e-6
    assert pricing.lookup("openrouter", "openai/gpt-y").cache_read == 1e-6  # no cache price listed: half of input
    assert pricing.lookup("openai", "gpt-y").output == 8e-6  # the vendor's own entry, not another lab's namesake
    assert pricing.lookup("mylocal", "gpt-y") is None  # ambiguous for an unknown provider
    assert pricing.lookup("openai", "never-heard-of-it") is None and pricing.lookup("openrouter", "freebie/model") is None
    assert (auth.home() / "price_catalog.json").is_file()  # cached for next time

    main(["prices", "--set", "mylocal:gpt-y", "0.5", "1.5"])
    assert pricing.lookup("mylocal", "gpt-y").output == 1.5e-6
    main(["prices", "anthropic:claude-x-1", "openai:nope"])
    out = capsys.readouterr().out
    assert "$3.00 in / $15.00 out per million tokens" in out and "openai:nope: price unknown" in out


def test_cost_is_estimated_from_tokens_and_caps_the_run(fake, tmp_path):
    fake.pricing = {"anthropic/claude-x-1": {"prompt": "0.000003", "completion": "0.000015"}}
    auth.save_provider("anthropic", api_key="sk-ant", default_model="claude-x-1")
    tu = lambda i, name, inp: {"type": "tool_use", "id": i, "name": name, "input": inp}  # noqa: E731
    usage = {"input_tokens": 1000, "cache_read_input_tokens": 9000, "cache_creation_input_tokens": 0, "output_tokens": 500}
    step = lambda block: {"content": [block], "stop_reason": "tool_use", "usage": usage}  # noqa: E731
    fake.script = [step(tu("a", "Bash", {"command": "true"})),
                   step(tu("b", "Finish", {"status": "succeeded", "summary": "ok"}))]
    budget = Budget(max_usd=1.0)
    res = asyncio.run(RouterBackend(budget=budget).run(_agent(""), "x", tmp_path, tmp_path / "l.jsonl"))
    per_step = 1000 * 3e-6 + 9000 * 3e-7 + 500 * 15e-6  # fresh input + cached input at a tenth + output
    assert res.cost_usd is None and res.cost_est_usd == pytest.approx(2 * per_step)
    assert (res.tokens_in, res.tokens_cache_read, res.tokens_out) == (20000, 18000, 1000)
    assert budget.usd == pytest.approx(2 * per_step) and budget.unpriced_tokens == 0

    fake.script = [step(tu("a", "Bash", {"command": "true"})), step(tu("b", "Bash", {"command": "true"}))]
    tight = Budget(max_usd=per_step * 0.9)  # the estimated spend stops the agent mid-assignment
    res = asyncio.run(RouterBackend(budget=tight).run(_agent(""), "x", tmp_path, tmp_path / "l.jsonl"))
    assert res.status == "blocked" and "budget" in res.summary and len(fake.script) == 1


ESTIMATED = WORKFLOW.replace("tasks: [{id: first,", "tasks: [{estimate: {minutes: 2, input_tokens: 1000000, "
                             "output_tokens: 10000, cached: 0.9}, id: first,").replace(
    "tasks: [{id: second,", "tasks: [{estimate: {minutes: 3, input_tokens: 2000000, output_tokens: 20000, "
                            "cached: 0.9}, id: second,")


def test_estimate_before_run_and_history_after(fake, tmp_path, capsys):
    fake.pricing = {"openai/big-model": {"prompt": "0.000002", "completion": "0.00001"}}
    auth.save_provider("openai", api_key="sk-a", default_model="big-model")
    auth.save_provider("other", api_key="", base_url=fake.url, api="openai")
    wf_file = tmp_path / "wf.yaml"
    wf_file.write_text(ESTIMATED, encoding="utf-8")
    proj = tmp_path / "proj"
    wf = load_workflow(wf_file, project_root=proj)
    est = estimate.compute(wf, proj)
    assert est.assignments == 2 and est.minutes == pytest.approx((5 * 0.8, 5 * 3.0))
    one = (100_000 * 2e-6 + 900_000 * 1e-6 + 10_000 * 1e-5)  # agent a on openai:big-model; b's model has no price
    assert est.cost == pytest.approx((one * 0.7, one * 2.5)) and est.unpriced == ["other:small-model"]
    text = "\n".join(est.lines())
    assert "about 4 to 15 minutes" in text and "other:small-model: price unknown" in text and "$2.00 in" in text

    fake.script = _finish_after_write("a.txt") + _finish_after_write("b.txt")
    main_args = ["run", str(wf_file), "-p", str(proj)]
    with pytest.raises(SystemExit) as e:
        main(main_args)
    out = capsys.readouterr().out
    assert e.value.code == 0 and "Estimate for this run (2 agent assignments to do)" in out
    assert "All stages complete. Time: " in out and "estimated from list prices" in out and "no known price" in out
    assert json.loads((proj / "reports/estimate.json").read_text(encoding="utf-8"))["assignments"] == 2
    est = estimate.compute(load_workflow(wf_file, project_root=proj), proj)  # finished: nothing left, history shown
    text = "\n".join(est.lines())
    assert est.assignments == 0 and "Nothing left to do" in text and "Your 1 earlier complete run" in text


def test_estimate_without_a_connected_model_still_explains_cost(fake, tmp_path):
    wf_file = tmp_path / "wf.yaml"
    wf_file.write_text(ESTIMATED, encoding="utf-8")
    text = "\n".join(estimate.compute(load_workflow(wf_file, project_root=tmp_path / "p"), tmp_path / "p").lines())
    assert "Time    about" in text and ("price unknown" in text or "no model is connected yet" in text)
    # a provider:model spec is priced even before login, and Anthropic models via OpenRouter get Anthropic's cache discount
    pricing.set_user_price("openrouter:anthropic/some-model", 1.0, 5.0)
    price = pricing.lookup("openrouter", "anthropic/some-model")
    assert price.cache_read == pytest.approx(0.1e-6) and price.cache_write == pytest.approx(1.25e-6)
