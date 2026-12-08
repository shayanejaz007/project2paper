"""project2paper CLI.

  project2paper login  [PROVIDER]                 connect a model provider (OpenRouter account, API key, Claude Code)
  project2paper auth | models [PROVIDER] | logout PROVIDER
  project2paper plan   WORKFLOW --project DIR [--set k=v] [--assign task=agent]
  project2paper run    WORKFLOW --project DIR [--set k=v] [--assign task=agent] [--model agent=provider:model]
  project2paper status --project DIR
  project2paper config init [--global] | config show [WORKFLOW]   settings file (model, limits, inputs)
  project2paper agents WORKFLOW | workflows | doctor [--live]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import yaml

from . import settings as settings_mod
from .auth import AuthError
from .backends import Budget, ClaudeBackend, MockBackend, RouterBackend
from .config import ConfigError, load_workflow
from .engine import Engine


REPO = Path(__file__).resolve().parents[1]


def load_dotenv() -> None:
    """KEY=VALUE lines from .env in the current directory and the project2paper checkout (never overrides)."""
    for f in (Path.cwd() / ".env", REPO / ".env"):
        if not f.is_file():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip().removeprefix("export "), v.strip().strip('"').strip("'")
            if k and v and k not in os.environ:
                os.environ[k] = v


def resolve_workflow(name: str) -> str:
    """Accept a path, or the short name of a bundled workflow (e.g. `paper2mcp`)."""
    p = Path(name)
    if p.is_file():  # a folder with the same name (such as this package's own) is not a workflow
        return str(p)
    for cand in (REPO / "workflows" / name, REPO / "workflows" / f"{name}.yaml"):
        if cand.is_file():
            return str(cand)
    raise SystemExit(f"workflow not found: {name} (bundled: "
                     + ", ".join(sorted(x.stem for x in (REPO / 'workflows').glob('[!_]*.yaml'))) + ")")


def _pairs(items: list[str] | None, flag: str) -> dict[str, str]:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"{flag} expects key=value, got {it!r}")
        k, v = it.split("=", 1)
        out[k.strip()] = v
    return out


def _fill_default_model(wf, model: str | None) -> None:
    """`model:` from the settings file, for every agent the workflow and the flags left without one."""
    if not model:
        return
    for name, agent in wf.agents.items():
        if agent.kind != "shell" and not agent.model and name not in wf.model_overrides:
            wf.model_overrides[name] = model
    wf.build_agents()


def _load(args):
    wf = load_workflow(args.workflow, overrides=_pairs(args.set, "--set"),
                       assign=_pairs(getattr(args, "assign", None), "--assign"),
                       models=_pairs(getattr(args, "model", None), "--model"),
                       project_root=Path(args.project))
    _fill_default_model(wf, getattr(args, "default_model", None))
    missing = [v for v in wf.required_vars if v not in wf.vars or wf.vars[v] in (None, "")]
    if missing:
        hints = "\n".join(f"  --set {m}=...   {wf.var_help.get(m, '')}" for m in missing)
        where = (" or under `set:` in your settings file (project2paper config show)"
                 if getattr(args, "settings", None) and args.settings.files else
                 " (or put them in a settings file: project2paper config init)")
        raise SystemExit(f"missing required variables{where}:\n{hints}")
    errors = wf.validate(allow_same_agent=getattr(args, "allow_same_agent", False))
    if errors:
        raise SystemExit("workflow is invalid:\n  " + "\n  ".join(errors))
    return wf


def cmd_agents(args):
    from .config import load_workflow as lw
    wf = lw(args.workflow, project_root=Path("."))
    for a in wf.agents.values():
        tools = "shell" if a.kind == "shell" else ", ".join(a.tools)
        print(f"{a.name:28} role={a.role:12} model={a.model or 'default':22} tools=[{tools}]")
        if a.description:
            print(f"{'':28} {a.description}")


def cmd_plan(args):
    wf = _load(args)
    eng = Engine(wf, MockBackend(), Path(args.project), resume=True, log=lambda *_: None)
    print(f"Workflow: {wf.name}\n{wf.description.strip()}\n")
    try:
        models = RouterBackend().preflight(wf.agents.values())
    except AuthError as e:
        models = {}
        print(f"Note: {e}\n")
    print("Agents:")
    for a in wf.agents.values():
        where = "" if a.kind == "shell" else f", runs on {models.get(a.name, a.model or 'default model')}"
        print(f"  - {a.name} ({a.kind}, role={a.role}{where})")
    print("\nStages (each stage is a barrier; tasks inside run in parallel up to "
          f"max_parallel={args.max_parallel or wf.max_parallel}):")
    for i, st in enumerate(wf.stages, 1):
        print(f"\n  {i}. {st.id}  {('- ' + st.description) if st.description else ''}")
        insts = eng.expand(st, allow_missing=True)
        for inst in insts:
            t = inst.spec
            extra = []
            if t.depends_on:
                extra.append("after " + ",".join(t.depends_on))
            if t.independent_from:
                extra.append("independent of " + ",".join(t.independent_from))
            if t.pairs_with:
                extra.append("verifies " + t.pairs_with)
            if inst.summary.startswith("fan-out"):
                extra.append(inst.summary)
            print(f"     • {inst.assignment:34} → {t.agent:26} {'; '.join(extra)}")
        for g in st.gates:
            print(f"     ◦ gate: {json.dumps(g)[:110]}")
    print()
    _show_estimate(wf, args)


def _show_estimate(wf, args, save: bool = False):
    from . import estimate
    try:
        est = estimate.compute(wf, Path(args.project), args.max_parallel)
    except Exception as e:  # noqa: BLE001 - an estimate must never block a run
        print(f"(no estimate available: {e})")
        return None
    print("\n".join(est.lines()))
    if save and est.profiled and est.assignments:
        out = Path(args.project) / "reports" / "estimate.json"
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(est.as_dict(), indent=2), encoding="utf-8")
    return est


def cmd_estimate(args):
    _show_estimate(_load(args), args)


def cmd_prices(args):
    from . import auth, pricing
    if args.set:
        spec, pin, pout = args.set
        try:
            pricing.set_user_price(spec, float(pin), float(pout))
        except ValueError:
            raise SystemExit("usage: project2paper prices --set provider:model IN OUT   (dollars per million tokens)")
        print(f"Saved: {spec} at ${float(pin):.2f} in / ${float(pout):.2f} out per million tokens.")
        return
    if args.refresh:
        print(f"{len(pricing.catalog(refresh=True))} list prices loaded from OpenRouter's public model list.")
    specs = args.spec or [f"{p.name}:{p.default_model}" for p in auth.configured() if p.default_model]
    if not specs:
        print("Name a model, for example: project2paper prices anthropic:MODEL")
    for spec in specs:
        provider, _, model = spec.partition(":")
        price = pricing.lookup(provider, model)
        print(f"  {spec}: " + (price.describe() if price else
                               "price unknown. Set it with `project2paper prices --set SPEC IN OUT`."))
    print("Prices are list prices used for estimates and spending caps; your provider's bill is authoritative.")


def cmd_run(args):
    wf = _load(args)
    budget = Budget(args.max_usd, args.max_tokens)
    if args.backend == "mock":
        backend = MockBackend()
    elif args.backend == "claude":
        backend = ClaudeBackend(verbose=args.verbose)
    else:
        backend = RouterBackend(verbose=args.verbose)
        try:
            plan = backend.preflight(wf.agents.values())
        except AuthError as e:
            raise SystemExit(str(e))
        used = sorted(set(plan.values()))
        print("Models: " + (used[0] if len(used) == 1 else "; ".join(f"{a}={m}" for a, m in plan.items())))
        _show_estimate(wf, args, save=True)
    ask = input if sys.stdin is not None and sys.stdin.isatty() else None  # author approvals in this terminal
    eng = Engine(wf, backend, Path(args.project), max_parallel=args.max_parallel, resume=not args.no_resume,
                 budget=budget, ask=ask)
    if args.retry_excluded and eng.ledger.state.get("exclusions"):
        print(f"clearing {len(eng.ledger.state['exclusions'])} exclusion(s) so they are attempted again")
        eng.ledger.state["exclusions"] = []
        eng.ledger.save()
    only = set(args.only_stage) if args.only_stage else None
    try:
        ok = asyncio.run(eng.run(only=only, start_at=args.from_stage))
    except KeyboardInterrupt:
        print(f"\nInterrupted. {eng.spend()}\nRun the same command again to resume; finished work is kept.")
        sys.exit(130)
    if not ok:
        print(f"\nStopped before the end. {eng.spend()}\nFix the cause above and run the same command "
              f"again: finished work is kept.")
    elif args.backend != "mock" and not only and not args.from_stage and not eng.skipped_any:
        from . import estimate
        estimate.record(wf.name, estimate._models(wf), (time.time() - eng.started) / 60,
                        eng.total_cost + eng.total_est, eng.total_tokens - eng.total_out, eng.total_out)
    if args.max_usd is not None and eng.unpriced_tokens:
        print(f"Note: {eng.unpriced_tokens:,} tokens had no known price, so --max-usd could not count them. "
              f"Set a price with `project2paper prices --set SPEC IN OUT`, or cap with --max-tokens.")
    print(f"\nLedger: {eng.ledger.path}")
    sys.exit(0 if ok else 1)


def cmd_approve(args):
    """Record the author's decision on a checkpoint a run stopped at (no terminal was attached)."""
    import json as _json
    from .ledger import sha256_file, utcnow
    root = Path(args.project).resolve()
    adir = root / "approvals"
    pending = sorted(adir.glob("*.pending.json")) if adir.is_dir() else []
    if not args.id:
        if not pending:
            print("No approval is waiting in this run.")
        for p in pending:
            d = _json.loads(p.read_text(encoding="utf-8"))
            print(f"{d['id']}: {d.get('title', '')} (asked {d.get('at', '')})")
            print(d.get("shown", ""))
            print()
        return
    pend = adir / f"{args.id}.pending.json"
    if not pend.is_file():
        raise SystemExit(f"No approval named {args.id!r} is waiting in {root}. "
                         f"Waiting: {', '.join(p.name[:-13] for p in pending) or 'none'}")
    d = _json.loads(pend.read_text(encoding="utf-8"))
    changed = [f for f, h in d["files"].items() if not (root / f).is_file() or sha256_file(root / f) != h]
    if changed:
        raise SystemExit(f"These files changed after they were shown, so the decision would not cover them: "
                         f"{changed}. Run the workflow again to see the current version.")
    old = adir / f"{args.id}.json"
    history = _json.loads(old.read_text(encoding="utf-8")).get("history", []) if old.is_file() else []
    if args.changes:
        entry = {"decision": "changes_requested", "by": "author", "at": utcnow(), "feedback": args.changes}
    else:
        entry = {"decision": "approved", "by": "author", "at": utcnow(), **({"note": args.note} if args.note else {})}
    rec = {"id": d["id"], "title": d.get("title", d["id"]), **entry, "files": d["files"], "history": history + [entry]}
    old.write_text(_json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pend.unlink()
    what = "Changes requested" if args.changes else "Approved"
    print(f"{what}: {rec['title']}. Run the same `project2paper run` command again to continue.")


def cmd_config(args):
    if args.action == "init":
        path = settings_mod.user_file() if args.globally else Path(args.config or settings_mod.FILE_NAME)
        settings_mod.init(path, force=args.force)
        print(f"Wrote {path}\nEdit it, then check what applies with: project2paper config show WORKFLOW")
        return
    wf_path = resolve_workflow(args.workflow) if args.workflow else None
    s = settings_mod.load(Path(wf_path).stem if wf_path else None, args.config)
    print("Settings files (later ones win; command-line flags win over both):")
    for f in (settings_mod.user_file(), settings_mod.project_file(args.config) or Path.cwd() / settings_mod.FILE_NAME):
        print(f"  {'found  ' if f in s.files else 'missing'} {f}")
    if not s.files:
        print("\nNo settings file yet. Create one with: project2paper config init")
        return
    print()
    for key in settings_mod.SCALARS:
        if s.get(key) is not None:
            print(f"  {key:13} {s.get(key)!s:40} ({s.source[key]})")
    for key in settings_mod.MAPS:
        for name, value in s.maps[key].items():
            print(f"  {key + '.' + name:28} {value!s:30} ({s.source[key + '.' + name]})")
    if not wf_path:
        print("\nName a workflow to see each agent's model: project2paper config show")
        return
    ns = argparse.Namespace(workflow=wf_path, set=[], model=[], assign=[], project=None, provider=None,
                            max_usd=None, max_tokens=None, max_parallel=None, verbose=False, settings=s)
    settings_mod.apply(s, ns, wf_path)
    if ns.provider:
        os.environ["PROJECT2PAPER_PROVIDER"] = ns.provider
    wf = load_workflow(wf_path, overrides=_pairs(ns.set, "set"), models=_pairs(ns.model, "models"),
                       assign=_pairs(ns.assign, "assign"), project_root=Path(ns.project or "."))
    _fill_default_model(wf, getattr(ns, "default_model", None))
    try:
        plan = RouterBackend().preflight(wf.agents.values())
    except AuthError as e:
        plan = {}
        print(f"\nNote: {e}")
    print(f"\nAgents in {Path(wf_path).stem} and the model each would use:")
    for a in wf.agents.values():
        if a.kind != "shell":
            print(f"  {a.name:24} {plan.get(a.name, a.model or 'your default provider and model')}")


def cmd_workflows(args):
    from .config import load_workflow
    for f in sorted((REPO / "workflows").glob("[!_]*.yaml")):
        wf = load_workflow(f, project_root=Path("/tmp/project2paper-list"))
        req = ", ".join(f"{v}=" for v in wf.required_vars)
        print(f"{f.stem:16} {' '.join(wf.description.split())[:90]}")
        print(f"{'':16} required: {req or '-'}")


def cmd_status(args):
    p = Path(args.project) / args.ledger
    if not p.exists():
        raise SystemExit(f"no ledger at {p}")
    st = json.loads(p.read_text(encoding="utf-8"))
    runs = st.get("runs", []) + st.get("other_runs", [])
    latest: dict[str, dict] = {}
    for r in runs:
        a = r.get("assignment", r["id"])
        if a not in latest or r["started_at"] > latest[a]["started_at"]:
            latest[a] = r
    cost = sum(r.get("cost_usd") or 0 for r in runs)
    tokens = sum((r.get("tokens_in") or 0) + (r.get("tokens_out") or 0) for r in runs)
    print(f"{len(runs)} attempts, {len(latest)} assignments, total agent spend ${cost:.4f}, {tokens:,} tokens\n")
    for a, r in sorted(latest.items(), key=lambda kv: kv[1]["started_at"]):
        print(f"  {r['status']:10} {a:36} agent={r.get('agent', '?'):24} attempts="
              f"{sum(1 for x in runs if x.get('assignment') == a)}")
    for e in st.get("exclusions", []):
        print(f"  excluded   {e['kind']}:{e['id']} — {e['reason'][:100]}")
    if st.get("completion"):
        print(f"\ncompletion evidence recorded at {st['completion']['finished_at']}")


def _paper_checks(run_dir: str, *commands: str) -> int:
    """Run project2paper's checker (presets/project2paper/scripts/p2p.py) inside a run folder."""
    import subprocess
    root = Path(run_dir)
    if not (root / "experiments").is_dir() and not (root / "paper").is_dir():
        raise SystemExit(f"{root} is not a project2paper run folder")
    script = Path(__file__).resolve().parent.parent / "presets" / "project2paper" / "scripts" / "p2p.py"
    worst = 0
    for cmd in commands:
        rc = subprocess.run([sys.executable, str(script), cmd], cwd=root,
                            env={**os.environ, "PYTHONUTF8": "1"}).returncode
        worst = worst or rc
    return worst


def cmd_results(args):
    """The experiments' results and findings, as the author reviews them."""
    sys.exit(_paper_checks(args.project, "results-show"))


def cmd_check(args):
    """Re-check a finished paper: every number traces to a recorded result, every citation is real."""
    sys.exit(_paper_checks(args.project, "numbers", "cite-check"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="project2paper", description="A team of AI agents writes a well-cited "
                                 "research paper about your project (Paper2Agent architecture). The default "
                                 "workflow is project2paper; the Paper2Agent workflows and your own also run.")
    from . import __version__
    ap.add_argument("--version", action="version", version=f"project2paper {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, needs_wf=True):
        if needs_wf:
            p.add_argument("workflow", nargs="?", default="project2paper",
                           help="workflow name or YAML file (default: project2paper)")
        p.add_argument("--project", "-p", default=None,
                       help="output project directory (or `output_dir:` in your settings file)")
        p.add_argument("--config", default=None, metavar="FILE",
                       help=f"settings file to use instead of ./{settings_mod.FILE_NAME}")
        p.add_argument("--set", action="append", metavar="VAR=VALUE", help="set a workflow variable")
        p.add_argument("--assign", action="append", metavar="TASK=AGENT", help="reassign a task to another agent")
        p.add_argument("--model", action="append", metavar="AGENT=MODEL",
                       help="override one agent's model, e.g. reviewer=openai:gpt-x or writer=openrouter:vendor/model")
        p.add_argument("--provider", default=None, metavar="NAME",
                       help="provider to use for this run instead of your default (see `project2paper auth`)")
        p.add_argument("--allow-same-agent", action="store_true",
                       help="permit a verifier to use the same agent definition as the task it verifies")
        p.add_argument("--max-parallel", type=int, default=None)

    p = sub.add_parser("plan", help="validate and show the assignment plan without running agents")
    common(p)
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("run", help="run the workflow")
    common(p)
    p.add_argument("--backend", choices=["auto", "mock", "claude"],
                   default=os.environ.get("PROJECT2PAPER_BACKEND", "auto"),
                   help="auto (default: each agent's provider), mock (no model calls), or claude (force the "
                        "Claude Code backend); nested runs inherit it via PROJECT2PAPER_BACKEND")
    p.add_argument("--max-usd", type=float, default=None, metavar="N",
                   help="stop the run when spend (reported, or estimated from list prices) reaches N dollars")
    p.add_argument("--max-tokens", type=int, default=None, metavar="N",
                   help="stop the run when total tokens (input + output) reach N")
    p.add_argument("--from-stage", default=None, help="skip stages before this one")
    p.add_argument("--only-stage", action="append", help="run only these stages (repeatable)")
    p.add_argument("--no-resume", action="store_true", help="re-run assignments even if already verified")
    p.add_argument("--retry-excluded", action="store_true", help="re-attempt previously excluded items")
    p.add_argument("--verbose", "-v", action="store_true", help="stream agent text/tool calls")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("approve", help="approve, or request changes to, what a run is waiting on "
                                       "(the experiment plan, the results) when it ran without a terminal")
    p.add_argument("-p", "--project", required=True, help="run folder")
    p.add_argument("id", nargs="?", help="checkpoint to decide on; leave out to list waiting ones")
    p.add_argument("--changes", default=None, metavar="TEXT", help="request these changes instead of approving")
    p.add_argument("--note", default=None, help="note kept with the approval")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("status", help="summarise the run ledger")
    p.add_argument("--project", "-p", required=True)
    p.add_argument("--ledger", default="reports/agent-runs.json")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("results", help="show a paper run's experiment results and findings")
    p.add_argument("--project", "-p", required=True, help="run folder")
    p.set_defaults(func=cmd_results)

    p = sub.add_parser("check", help="re-check a paper: every number and citation against the evidence")
    p.add_argument("--project", "-p", required=True, help="run folder")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("agents", help="list agents defined in a workflow")
    p.add_argument("workflow", nargs="?", default="project2paper", help="default: project2paper")
    p.set_defaults(func=cmd_agents)

    p = sub.add_parser("estimate", help="estimate the time and cost of a run without starting it")
    common(p)
    p.set_defaults(func=cmd_estimate)

    p = sub.add_parser("prices", help="show or set the model prices used for cost estimates")
    p.add_argument("spec", nargs="*", help="provider:model (default: your default models)")
    p.add_argument("--set", nargs=3, metavar=("SPEC", "IN", "OUT"), help="set a price in dollars per million tokens")
    p.add_argument("--refresh", action="store_true", help="reload list prices now")
    p.set_defaults(func=cmd_prices)

    p = sub.add_parser("config", help="create or inspect the settings file (model, limits, workflow inputs)")
    p.add_argument("action", choices=["init", "show"], help="init = write a commented template; "
                   "show = print the settings that apply")
    p.add_argument("workflow", nargs="?", default="project2paper", help="show: workflow whose agents to list (default: project2paper)")
    p.add_argument("--global", dest="globally", action="store_true",
                   help="init: write ~/.project2paper/config.yaml (your defaults everywhere) instead of ./project2paper.yaml")
    p.add_argument("--force", action="store_true", help="init: replace an existing file")
    p.add_argument("--config", default=None, metavar="FILE", help="a settings file other than ./project2paper.yaml")
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("workflows", help="list bundled workflows")
    p.set_defaults(func=cmd_workflows)

    from . import login_cli
    p = sub.add_parser("login", help="connect a model provider: OpenRouter account, an API key, Claude Code, "
                                     "or a custom endpoint")
    p.add_argument("provider", nargs="?", help="openrouter | anthropic | openai | google | claude-code | custom")
    p.add_argument("--key", help="API key (prefer the hidden prompt or --key-stdin: this one lands in shell history)")
    p.add_argument("--key-stdin", action="store_true", help="read the API key from standard input")
    p.add_argument("--model", help="default model id for this provider")
    p.add_argument("--default", nargs="?", const=True, default=False, metavar="NAME",
                   help="make this provider the default (or: --default NAME to switch without logging in)")
    p.add_argument("--no-browser", action="store_true", help="OpenRouter: paste the code instead of a local callback")
    p.add_argument("--name", help="custom: short name for the endpoint")
    p.add_argument("--base-url", help="custom: base URL, e.g. http://localhost:11434/v1")
    p.add_argument("--api", choices=["openai", "anthropic"], help="custom: wire format (default openai)")
    p.add_argument("--skip-verify", action="store_true", help="save without checking the credential")
    p.set_defaults(func=login_cli.cmd_login)

    p = sub.add_parser("logout", help="remove a stored credential")
    p.add_argument("provider", nargs="?")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=login_cli.cmd_logout)

    p = sub.add_parser("auth", help="show which providers are connected and which is the default")
    p.set_defaults(func=login_cli.cmd_auth)

    p = sub.add_parser("models", help="list the models a provider offers")
    p.add_argument("provider", nargs="?")
    p.add_argument("--filter", "-f", help="only ids containing this text")
    p.set_defaults(func=login_cli.cmd_models)

    p = sub.add_parser("doctor", help="check Python, providers, tools and workflows")
    p.add_argument("--live", action="store_true", help="also make one tiny real agent call")
    p.set_defaults(func=lambda a: sys.exit(__import__("project2paper.doctor", fromlist=["run"]).run(a.live)))

    load_dotenv()
    # tools installed next to this interpreter (uv, pytest...) are visible to shell steps, gates and agents
    os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
    args = ap.parse_args(argv)
    if getattr(args, "workflow", None) and args.cmd != "config":
        args.workflow = resolve_workflow(args.workflow)
    if args.cmd in ("run", "plan", "estimate"):
        try:
            args.settings = settings_mod.load(Path(args.workflow).stem, args.config)
            settings_mod.apply(args.settings, args, args.workflow)
        except settings_mod.SettingsError as e:
            raise SystemExit(f"settings error: {e}")
        if not args.project:
            raise SystemExit("say where the run goes: -p DIR, or `output_dir:` in your settings file")
        if args.settings.files and args.cmd == "run":
            print("Settings: " + ", ".join(str(f) for f in args.settings.files))
    if getattr(args, "provider", None) and args.cmd in ("run", "plan", "estimate"):
        os.environ["PROJECT2PAPER_PROVIDER"] = args.provider  # also inherited by nested runs
    try:
        args.func(args)
    except ConfigError as e:
        raise SystemExit(f"config error: {e}")
    except settings_mod.SettingsError as e:
        raise SystemExit(f"settings error: {e}")
    except AuthError as e:
        raise SystemExit(str(e))
    except BrokenPipeError:  # output piped into a pager/head that closed early
        try:
            sys.stdout.close()
        except OSError:
            pass
        os._exit(0)
    except yaml.YAMLError as e:
        raise SystemExit(f"YAML error in workflow file (quote values containing ': ', '{{' or '[', "
                         f"or use a | block):\n{e}")


if __name__ == "__main__":
    main()
