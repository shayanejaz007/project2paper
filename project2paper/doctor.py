"""`project2paper doctor`: check that everything a real run needs is in place."""
from __future__ import annotations

import asyncio
import importlib.metadata as md
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OK, WARN, FAIL = "ok", "warn", "FAIL"


def _ver(cmd: list[str]) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        text = (out.stdout or out.stderr).strip().splitlines()
        return text[0] if out.returncode == 0 and text else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def checks(live: bool) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    add = lambda status, name, detail: rows.append((status, name, detail))  # noqa: E731

    v = sys.version_info
    add(OK if v >= (3, 10) else FAIL, "python", f"{sys.version.split()[0]} at {sys.executable}"
        + ("" if v >= (3, 10) else " (need 3.10+)"))

    for pkg, need in (("pyyaml", True), ("claude-agent-sdk", False), ("fastmcp", False), ("pytest", False)):
        try:
            add(OK, pkg, md.version(pkg))
        except md.PackageNotFoundError:
            why = {"claude-agent-sdk": " (only needed for the Claude Code login: pip install claude-agent-sdk)"}
            add(FAIL if need else WARN, pkg, "not installed" + why.get(pkg, " (needed only for tests/MCP checks)"))

    from . import auth
    try:
        store = auth.load_store()
        usable = auth.configured(store)
        for p in usable:
            if p.api == "claude-code":
                if os.environ.get("ANTHROPIC_API_KEY"):
                    how = "ANTHROPIC_API_KEY is set"
                elif (Path.home() / ".claude" / ".credentials.json").exists() or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
                    how = "Claude sign-in found"
                elif os.environ.get("CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST"):
                    how = "sign-in provided by the host environment"
                else:
                    how = "installed; sign-in not detected (run `claude` then /login; macOS keychain is not visible here)"
                add(OK, "provider claude-code", how)
            else:
                add(OK if p.default_model else WARN, f"provider {p.name}",
                    f"key {p.masked_key or 'none'} ({p.source})" + (f", default model {p.default_model}"
                    if p.default_model else f"; no default model: project2paper login {p.name} --model ID"))
        if not usable:
            add(FAIL, "model provider", "none connected: run `project2paper login`")
        else:
            try:
                d = auth.default_provider(store)
                add(OK, "default provider", d.name + (f" ({d.default_model})" if d.default_model else ""))
            except auth.AuthError as e:
                add(WARN, "default provider", str(e))
    except auth.AuthError as e:
        add(FAIL, "model provider", str(e))

    add(OK if shutil.which("git") else FAIL, "git", _ver(["git", "--version"]) or "not found")
    uv = shutil.which("uv")
    add(OK if uv else WARN, "uv", _ver(["uv", "--version"]) if uv else
        "not found (needed by paper2skill; recommended for paper2mcp environments): pip install uv")
    tex = shutil.which("latexmk") or shutil.which("pdflatex") or shutil.which("tectonic")
    add(OK if tex else WARN, "LaTeX (optional)", tex or
        "not found: project2paper still writes main.tex, but cannot build the PDF (install TeX Live or MacTeX)")
    r = shutil.which("Rscript")
    add(OK if r else WARN, "R (optional)", _ver(["Rscript", "--version"]) if r else
        "not found — only needed for R-route repositories (https://cran.r-project.org)")

    from .config import load_workflow
    for wf_path in sorted((REPO / "workflows").glob("[!_]*.yaml")):
        try:
            wf = load_workflow(wf_path, overrides={v: "x" for v in ("repo_url", "paper", "skill_name", "topic", "project")},
                               project_root=Path("/tmp/project2paper-doctor"))
            errs = wf.validate()
            add(OK if not errs else FAIL, f"workflow {wf_path.stem}", "valid" if not errs else "; ".join(errs))
        except Exception as e:  # noqa: BLE001
            add(FAIL, f"workflow {wf_path.stem}", repr(e))

    for rel in ("presets/paper2mcp/scripts/verify_workflow.py", "presets/paper2mcp/scripts/verify_mcp_server.py",
                "presets/paper2skill/scripts/paper_bundle.py"):
        add(OK if (REPO / rel).is_file() else FAIL, "upstream " + Path(rel).name, rel)

    if live:
        add(*_live())
    return rows


def _live() -> tuple[str, str, str]:
    """One tiny real agent call through the default provider (fractions of a cent)."""
    from . import auth
    from .backends import RouterBackend
    from .config import AgentSpec
    try:
        provider, model = auth.resolve_model(os.environ.get("PROJECT2PAPER_DOCTOR_MODEL", ""))
    except auth.AuthError as e:
        return FAIL, "live agent call", str(e)
    agent = AgentSpec(name="doctor", role="doctor", tools=[], max_turns=3,
                      model=f"{provider.name}:{model}",
                      system_prompt="You are a connectivity check. Finish immediately as instructed.")
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / "project2paper-doctor"
    tmp.mkdir(parents=True, exist_ok=True)
    res = asyncio.run(RouterBackend().run(agent, "Report status succeeded with the one-word summary: pong", tmp,
                                          tmp / "doctor.jsonl"))
    label = f"{provider.name}:{model or 'default model'}"
    if res.status == "succeeded":
        spend = f"${res.cost_usd:.4f}" if res.cost_usd is not None else f"{res.tokens_in + res.tokens_out} tokens"
        return OK, "live agent call", f"{label} answered {res.summary[:40]!r} ({spend})"
    return FAIL, "live agent call", f"{label}: {res.status}: {res.summary[:300]}"


def run(live: bool = False) -> int:
    rows = checks(live)
    width = max(len(n) for _, n, _ in rows)
    for status, name, detail in rows:
        mark = {"ok": "✓", "warn": "!", "FAIL": "✗"}[status]
        print(f" {mark} {name:<{width}}  {detail}")
    fails = sum(1 for s, _, _ in rows if s == FAIL)
    print(f"\n{'All required checks passed.' if not fails else f'{fails} required check(s) failed.'}"
          + ("" if live else "  Run `project2paper doctor --live` to make one real agent call."))
    return 1 if fails else 0
