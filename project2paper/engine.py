
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import gates
from .bash import bash_path, shell_env
from .backends import Budget, MockBackend, RunResult
from .config import ConfigError, StageSpec, TaskSpec, Workflow, lookup, render
from .ledger import Ledger, sha256_file, utcnow


def _provider_limit(text: str) -> bool:
    """True for the summary backends.limit_reached() gives when a provider refuses requests (usage/rate limit)."""
    return "has stopped accepting requests for now" in (text or "")


@dataclass
class Instance:
    spec: TaskSpec
    assignment: str
    key: str | None
    ctx: dict[str, Any]
    prompt: str
    run: str | None
    owns: list[str]
    report: str | None
    expects: list[str]
    checks: list[dict]
    mock: dict[str, str]
    ledger_task: str
    skipped: bool = False
    state: str = "pending"  # pending|running|succeeded|failed|blocked|excluded|cancelled
    summary: str = ""
    done: asyncio.Event = field(default_factory=asyncio.Event)


def fmt_duration(seconds: float) -> str:
    s = int(round(seconds))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s" if m else f"{s}s"


class StageFailed(RuntimeError):
    pass


def _glob_root(p: str) -> str:
    """For ownership comparisons a glob owns its fixed directory prefix."""
    if not any(c in p for c in "*?["):
        return p
    head = p[: min(p.index(c) for c in "*?[" if c in p)]
    return head.rsplit("/", 1)[0] if "/" in head else ""


def _overlap(a: str, b: str) -> bool:
    if any(c in a for c in "*?[") and any(c in b for c in "*?["):
        import fnmatch
        if fnmatch.fnmatch(a, b) or fnmatch.fnmatch(b, a) or a == b:
            return True
        # two different globs over the same directory (e.g. pages/*.json vs plan.json) don't collide
        return False
    if any(c in a for c in "*?["):
        import fnmatch
        return fnmatch.fnmatch(b, a) or _overlap(_glob_root(a), b) and not b.startswith(_glob_root(a) + "/")
    if any(c in b for c in "*?["):
        return _overlap(b, a)
    a, b = a.rstrip("/"), b.rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def _as_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            out.extend(_as_list(x))
        return out
    return [v]


class Engine:
    def __init__(self, wf: Workflow, backend, project_root: Path, *, max_parallel: int | None = None,
                 resume: bool = True, log=print, budget: Budget | None = None, ask=None):
        self.wf = wf
        self.backend = backend
        self.root = project_root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_parallel = max_parallel or wf.max_parallel
        self.resume = resume
        self.log = log
        self.ledger = Ledger(self.root, wf.ledger.get("path", "reports/agent-runs.json"))
        self.logs = self.root / ".project2paper" / "logs"
        self.total_cost = 0.0  # reported by providers
        self.total_est = 0.0  # estimated from list prices where no cost is reported
        self.total_tokens = 0
        self.total_out = 0
        self.unpriced_tokens = 0
        self.started = time.time()
        self.skipped_any = False  # some work was reused from an earlier invocation
        self.budget = budget or Budget()
        self.ask = ask  # ask(prompt) -> answer, for author approvals; None when nobody is at the terminal
        if hasattr(backend, "budget"):
            backend.budget = self.budget
        self.upstream_ran = False  # once anything re-runs, every later stage re-runs (phase-barrier semantics)
        self.stage_index = {st.id: i for i, st in enumerate(wf.stages)}
        # earlier versions excluded items that a provider usage limit refused; those must be retried
        excl = self.ledger.state.get("exclusions", [])
        kept = [e for e in excl if not _provider_limit(e.get("reason", ""))]
        if len(kept) != len(excl):
            self.ledger.state["exclusions"] = kept
            self.ledger.save()

    # ------------------------------------------------------------------ expand
    def expand(self, stage: StageSpec, allow_missing: bool = False) -> list[Instance]:
        out: list[Instance] = []
        excluded = self.ledger.excluded_ids()
        for t in stage.tasks:
            items: list[tuple[str | None, Any]] = [(None, None)]
            if t.foreach:
                fe = render(t.foreach, self.wf.vars)
                src = self.root / fe["file"]
                if not src.is_file():
                    if allow_missing:
                        out.append(self._instance(t, None, None, placeholder=f"fan-out over {fe['file']}"))
                        continue
                    raise StageFailed(f"task {t.id}: foreach source {fe['file']} does not exist")
                data = json.loads(src.read_text(encoding="utf-8"))
                seq = lookup(data, fe["path"]) if fe.get("path") else data
                if not isinstance(seq, list):
                    raise StageFailed(f"task {t.id}: {fe['file']}:{fe.get('path')} is not a list")
                items, seen = [], set()
                for it in seq:
                    key = str(it[fe["key"]]) if isinstance(it, dict) else str(it)
                    excl_key = str(it.get(fe.get("exclude_by", fe["key"]))) if isinstance(it, dict) else key
                    if fe.get("skip_excluded", True) and excl_key in excluded:
                        continue
                    if key in seen:
                        continue
                    seen.add(key)
                    items.append((key, it))
                if not items and not fe.get("allow_empty", False):
                    raise StageFailed(f"task {t.id}: fan-out produced no assignments")
            for key, item in items:
                out.append(self._instance(t, key, item))
        # exclusive ownership among concurrently runnable assignments
        for i, a in enumerate(out):
            for b in out[i + 1:]:
                for pa in a.owns:
                    for pb in b.owns:
                        if _overlap(pa, pb):
                            raise ConfigError(f"ownership conflict in stage {stage.id}: {a.assignment} owns {pa!r}, "
                                              f"{b.assignment} owns {pb!r}")
        return out

    def _instance(self, t: TaskSpec, key: str | None, item: Any, placeholder: str | None = None) -> Instance:
        ctx = {**self.wf.vars, "item": item or {}, "key": key or "", "task_id": t.id,
               "agent": t.agent, "stage": t.stage}
        strict = placeholder is None
        r = lambda v: render(v, ctx, strict=strict)  # noqa: E731
        report = r(t.report) if t.report else None
        owns = [str(x) for x in _as_list(r(t.owns))]
        if report and not any(_overlap(report, o) for o in owns):
            owns.append(report)
        return Instance(
            spec=t, assignment=f"{t.id}[{key}]" if key is not None else (t.id if not placeholder else f"{t.id}[*]"),
            key=key, ctx=ctx, prompt=r(t.prompt), run=r(t.run) if t.run else None, owns=owns, report=report,
            expects=[str(x) for x in _as_list(r(t.expects))],
            checks=r(list(t.checks)), mock=r(dict(t.mock)),
            ledger_task=r(t.ledger_task) if t.ledger_task else (key or "project"),
            summary=placeholder or "")

    # ------------------------------------------------------------------ prompt
    def build_prompt(self, inst: Instance, attempt: int, feedback: str | None, context: list[str]) -> str:
        t = inst.spec
        parts = []
        if self.wf.preamble:
            parts.append(render(self.wf.preamble, inst.ctx, strict=False))
        parts.append(f"# Assignment `{inst.assignment}` (attempt {attempt})\n"
                     f"Workflow: {self.wf.name} | stage: {t.stage} | your agent role: {t.agent}\n"
                     f"Project root (your working directory): {self.root}")
        if inst.owns:
            parts.append("## Exclusive ownership\nYou may create/modify ONLY these paths (read anything):\n"
                         + "\n".join(f"- {o}" for o in inst.owns))
        if inst.report:
            parts.append(f"## Handoff report\nWrite your detailed report to `{inst.report}`.")
        if inst.expects:
            parts.append("## Required outputs (checked by the coordinator)\n" + "\n".join(f"- {e}" for e in inst.expects))
        parts.append("## Task\n" + inst.prompt.strip())
        if context:
            parts.append("## Upstream handoffs\n" + "\n".join(context))
        if feedback:
            parts.append("## Previous attempt was rejected\n" + feedback +
                         "\nFix the cause. Do not weaken checks or fabricate evidence to pass.")
        parts.append("## Finish\nEnd with the structured handoff: status (succeeded / failed / blocked), a concise "
                     "summary, blockers that retries cannot fix, and the project-relative outputs you produced. "
                     "Report 'blocked' for missing credentials, data or hardware instead of working around them.")
        return "\n\n".join(parts)

    def _context(self, inst: Instance, stage_idx: int, instances: list[Instance]) -> list[str]:
        lines: list[str] = []
        names = set(inst.spec.depends_on) | ({inst.spec.pairs_with} if inst.spec.pairs_with else set())
        for o in instances:
            if o.spec.id in inst.spec.depends_on and o.state == "succeeded":
                lines.append(f"- {o.assignment} ({o.spec.agent}): {o.summary[:800]}" +
                             (f" [report: {o.report}]" if o.report else ""))
        prev_ids = {t.id for t in self.wf.stages[stage_idx - 1].tasks} if stage_idx > 0 else set()
        for rec in self.ledger.all_runs:
            base = rec.get("assignment", "").split("[")[0]
            if rec.get("status") != "succeeded" or not (base in prev_ids or base in names):
                continue
            latest = self.ledger.latest_by_assignment(rec["assignment"])
            if latest is not rec:
                continue
            if inst.spec.pairs_with and base == inst.spec.pairs_with and inst.key and not rec["assignment"].endswith(f"[{inst.key}]"):
                continue
            lines.append(f"- {rec['assignment']} ({rec.get('agent')}): {rec.get('summary', '')[:600]}"
                         + (f" [report: {rec.get('report')}]" if rec.get("report") else ""))
        return lines[:40]

    # ------------------------------------------------------------------ resume
    def _still_valid(self, rec: dict) -> bool:
        if rec.get("status") != "succeeded":
            return False
        files = {**rec.get("produced_files", {}), **rec.get("tested_files", {})}
        if rec.get("report"):
            files[rec["report"]] = rec.get("report_sha256", "")
        for rel, h in files.items():
            p = self.root / rel
            if not p.is_file():
                return False
            cur = sha256_file(p)
            if cur == h:
                continue
            # a later successful run (e.g. a verifier repair) may legitimately own the newer revision
            my_stage = self.stage_index.get(rec.get("stage"), -1)
            superseded = any(
                r.get("status") == "succeeded" and r["started_at"] > rec["started_at"]
                and self.stage_index.get(r.get("stage"), -1) > my_stage  # only downstream repairs count
                and cur in ({**r.get("produced_files", {}), **r.get("tested_files", {})}.get(rel, ""),)
                for r in self.ledger.all_runs)
            if not superseded:
                return False
        if rec.get("pairs_assignment"):
            impl = self.ledger.latest_by_assignment(rec["pairs_assignment"])
            if not impl or impl["id"] != rec.get("implementation_run_id"):
                return False
        return True

    # ------------------------------------------------------------------ ownership enforcement
    def _foreign_snapshot(self, inst: Instance, instances: list[Instance]) -> dict[str, tuple[str, str]]:
        """Hashes of files recorded by earlier successful assignments that `inst` does not own.

        Exempt: paths owned by `inst`, by assignments that may run concurrently with it, and (for a
        verifier) the files of the implementation it is paired with, which it may legitimately repair.
        Returns {path: (sha256, owning assignment)}."""
        exempt = list(inst.owns)
        for o in instances:
            if o is not inst and not o.done.is_set():
                exempt += o.owns
        t = inst.spec
        if t.pairs_with:
            target = f"{t.pairs_with}[{inst.key}]" if inst.key is not None else t.pairs_with
            impl = self.ledger.latest_by_assignment(target)
            if impl:
                exempt += list(impl.get("produced_files", {}))
        owners: dict[str, tuple[str, str]] = {}
        for rec in sorted((r for r in self.ledger.all_runs if r.get("status") == "succeeded"),
                          key=lambda r: r.get("finished_at") or r.get("started_at") or ""):
            files = {**rec.get("produced_files", {}), **rec.get("tested_files", {})}
            if rec.get("report"):
                files[rec["report"]] = rec.get("report_sha256", "")
            for rel, h in files.items():
                owners[rel] = (h, rec.get("assignment", "?"))  # latest successful writer wins
        # compare against the hash the owner recorded (not the current disk), so a change made by an
        # earlier failed attempt is still caught on the retry
        return {rel: v for rel, v in owners.items() if not any(_overlap(rel, o) for o in exempt)}

    def _ownership_violations(self, snap: dict[str, tuple[str, str]]) -> list[str]:
        out = []
        for rel, (before, who) in snap.items():
            p = self.root / rel
            after = sha256_file(p) if p.is_file() else ""
            if after != before:
                out.append(f"ownership violated: {'deleted' if not after else 'modified'} {rel}, which is owned by "
                           f"{who}. Do not change other assignments' files; report the problem instead "
                           f"(the owning assignment must be re-run to change it)")
        return out

    # ------------------------------------------------------------------ run one
    async def run_instance(self, inst: Instance, stage_idx: int, instances: list[Instance], sem: asyncio.Semaphore):
        t = inst.spec
        dep_ran = False
        try:
            for dep in t.depends_on:
                dep_insts = [o for o in instances if o.spec.id == dep]
                same_key = [o for o in dep_insts if o.key == inst.key and inst.key is not None]
                for o in (same_key or dep_insts):
                    await o.done.wait()
                    dep_ran = dep_ran or not o.skipped
                    if o.state not in {"succeeded", "excluded"}:
                        inst.state, inst.summary = "cancelled", f"dependency {o.assignment} {o.state}"
                        self.log(f"  - {inst.assignment}: cancelled ({inst.summary})")
                        return
            prev = self.ledger.latest_by_assignment(inst.assignment)
            if self.resume and not dep_ran and not self.upstream_ran and prev and self._still_valid(prev):
                inst.state, inst.summary = "succeeded", prev.get("summary", "")
                inst.skipped = True
                self.skipped_any = True
                self.log(f"  = {inst.assignment}: already verified, skipping")
                return
            async with sem:
                await self._attempts(inst, stage_idx, instances)
        finally:
            inst.done.set()

    async def _attempts(self, inst: Instance, stage_idx: int, instances: list[Instance],
                        feedback: str | None = None):
        t = inst.spec
        agent = self.wf.agents[t.agent]
        role = t.role or agent.role
        audited = t.record and role in {"environment", "scanner", "executor", "implementer", "verifier"}
        last: dict | None = None
        for attempt in range(1, t.retries + 2):
            if self.budget.exceeded():
                inst.state = "blocked"
                inst.summary = f"run budget reached ({self.budget.describe()})"
                self.log(f"  ! {inst.assignment}: not started, {inst.summary}")
                return
            # archive any earlier terminal report sitting on the canonical path
            for rec in self.ledger.all_runs:
                if inst.report and rec.get("report") == inst.report and rec.get("status") != "running":
                    self.ledger.archive_report(rec)
            if inst.report and (self.root / inst.report).exists():
                (self.root / inst.report).unlink()
            run_id = self.ledger.next_attempt_id(inst.assignment.replace("[", "-").replace("]", "").replace("_", "-"))
            rec = self.ledger.start({
                "id": run_id, "role": role, "task": inst.ledger_task, "agent_id": "pending",
                "status": "running", "started_at": utcnow(), "owned_paths": list(inst.owns),
                "assignment": inst.assignment, "agent": agent.name, "stage": t.stage,
            }, audited=audited)
            last = rec
            self.log(f"  > {inst.assignment} -> agent '{agent.name}' (attempt {attempt}/{t.retries + 1})")
            log_path = self.logs / f"{run_id}.jsonl"
            add_dirs = [str(self.wf.base_dir)]
            foreign = self._foreign_snapshot(inst, instances)
            if agent.kind == "shell":
                res = await self._shell(inst, log_path)
            elif isinstance(self.backend, MockBackend):
                prompt = self.build_prompt(inst, attempt, feedback, self._context(inst, stage_idx, instances))
                files = dict(inst.mock)
                if inst.report and inst.report not in files:
                    files[inst.report] = json.dumps({"status": "succeeded", "assignment": inst.assignment})
                for e in inst.expects:
                    if not any(c in e for c in "*?[") and e not in files:
                        files[e] = "mock\n"
                res: RunResult = await self.backend.run(agent, prompt, self.root, log_path, add_dirs,
                                                        files=files, assignment=inst.assignment)
            else:
                prompt = self.build_prompt(inst, attempt, feedback, self._context(inst, stage_idx, instances))
                res = await self.backend.run(agent, prompt, self.root, log_path, add_dirs, owns=list(inst.owns),
                                             env=self.var_env(inst.ctx))
            self.total_cost += res.cost_usd or 0.0
            if res.cost_usd is None:
                self.total_est += res.cost_est_usd or 0.0
            self.total_tokens += res.tokens_in + res.tokens_out
            self.total_out += res.tokens_out
            if res.cost_usd is None and res.cost_est_usd is None:
                self.unpriced_tokens += res.tokens_in + res.tokens_out

            problems: list[str] = []
            check_env = {**os.environ, **self.var_env(inst.ctx)}
            if res.status != "succeeded":
                problems.append(f"agent reported {res.status}: {res.summary[:1200]}")
            problems += self._ownership_violations(foreign)
            for e in inst.expects:
                ok, msg = gates.check({"exists": e}, self.root)
                if not ok:
                    problems.append(msg)
            for c in inst.checks:
                ok, msg = gates.check(c, self.root, self.logs / run_id, check_env)
                if not ok:
                    problems.append(f"check failed: {msg}")
            # independence: the verifier must be a different session (and agent) than the implementer
            for other in t.independent_from:
                if res.session_id in self.ledger.sessions_for(other):
                    problems.append(f"independence violated: session {res.session_id} also ran {other}")
            if t.pairs_with:
                target = f"{t.pairs_with}[{inst.key}]" if inst.key is not None else t.pairs_with
                impl = self.ledger.latest_by_assignment(target)
                if not impl or impl.get("status") != "succeeded":
                    problems.append(f"no successful {target} to verify")
                else:
                    rec["implementation_run_id"] = impl["id"]
                    rec["pairs_assignment"] = impl["assignment"]
                    tested = self.ledger.hash_paths(list(impl.get("produced_files", {})))
                    rec["tested_files"] = tested
                    for f in tested:
                        if not any(_overlap(f, o) for o in rec["owned_paths"]):
                            rec["owned_paths"].append(f)
                    if not tested and not problems:
                        problems.append("paired implementation produced no files to test")

            status = "succeeded" if not problems else ("blocked" if res.status == "blocked" else "failed")
            if inst.report and not (self.root / inst.report).is_file():
                p = self.root / inst.report
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps({"generated_by": "project2paper-coordinator", "note":
                                         "agent did not write its report; coordinator recorded the outcome",
                                         "status": status, "summary": res.summary, "problems": problems}, indent=2), encoding="utf-8")
            exclude = {inst.report} if inst.report else set()
            rec.update({
                "agent_id": res.session_id, "status": status, "finished_at": utcnow(),
                "summary": res.summary, "problems": problems, "cost_usd": res.cost_usd, "turns": res.turns,
                "tokens_in": res.tokens_in, "tokens_out": res.tokens_out,
                "tokens_cache_read": res.tokens_cache_read, "tokens_cache_write": res.tokens_cache_write,
                "cost_est_usd": res.cost_est_usd, "provider": res.provider, "model": res.model,
                "produced_files": self.ledger.hash_paths(inst.owns, exclude=exclude | set(rec.get("tested_files", {}))),
            })
            if inst.report:
                rec["report"] = inst.report
                rec["report_sha256"] = sha256_file(self.root / inst.report)
            self.ledger.save()

            if status == "succeeded":
                inst.state, inst.summary = "succeeded", res.summary
                if agent.kind == "shell":
                    tail = res.summary.split(":", 1)[-1].strip().splitlines()
                    self.log(f"  ✓ {inst.assignment}" + (f"  → {tail[-1][:160]}" if tail else ""))
                else:
                    spend = (f"${res.cost_usd:.4f}" if res.cost_usd is not None
                             else f"about ${res.cost_est_usd:.4f}" if res.cost_est_usd is not None
                             else f"{res.tokens_in + res.tokens_out:,} tokens")
                    via = f", {res.provider}:{res.model}" if res.provider and res.model else ""
                    self.log(f"  ✓ {inst.assignment} ({res.turns or '-'} turns, {spend}{via})")
                return
            self.log(f"  ✗ {inst.assignment}: {'; '.join(problems)[:300]}")
            if status == "blocked":
                break
            feedback = "\n".join(f"- {p}" for p in problems)

        inst.summary = "; ".join(last.get("problems", []))[:1000] if last else "failed"
        if last and last["status"] == "blocked" and _provider_limit(inst.summary):
            # the provider refused the request (usage/rate limit): not the tutorial's fault, so never exclude it;
            # leave it blocked so the run pauses and a resume retries it
            inst.state = "blocked"
            self.log(f"  ! {inst.assignment}: paused by a provider usage limit; run the same command again later")
            return
        if t.on_failure == "exclude" and inst.key is not None and last and last.get("report"):
            self.ledger.exclude(t.exclude_kind, inst.key, inst.summary or "failed", last["report"])
            inst.state = "excluded"
            self.log(f"  ~ {inst.assignment}: excluded ({t.exclude_kind} {inst.key})")
        else:
            inst.state = "blocked" if last and last["status"] == "blocked" else "failed"

    def var_env(self, ctx: dict[str, Any]) -> dict[str, str]:
        """Workflow variables as P2P_<name>, for shell steps, checks, gates and agents' Bash commands
        (values with quotes or spaces then need no escaping)."""
        env: dict[str, str] = {}
        for k, v in ctx.items():
            if k == "env" or not isinstance(k, str) or not k.replace("_", "").isalnum():
                continue
            if isinstance(v, bool):
                env[f"P2P_{k}"] = "true" if v else "false"
            elif isinstance(v, (str, int, float)):
                env[f"P2P_{k}"] = str(v)
            elif k == "item":
                env["P2P_item"] = json.dumps(v)
        env["P2P_project_root"] = str(self.root)
        env["PROJECT2PAPER_BACKEND"] = os.environ.get("PROJECT2PAPER_BACKEND") or getattr(self.backend, "name", "auto")
        return env

    async def _shell(self, inst: Instance, log_path: Path) -> RunResult:
        """Deterministic step (clone, mkdir, packaging...) run by a `kind: shell` agent."""
        import uuid
        log_path.parent.mkdir(parents=True, exist_ok=True)
        env = shell_env({**os.environ, **self.var_env(inst.ctx)})
        proc = await asyncio.create_subprocess_exec(
            bash_path(), "-c", inst.run, cwd=self.root, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, env=env)
        out, _ = await proc.communicate()
        text = out.decode(errors="replace")
        log_path.write_text(f"$ {inst.run}\n[exit {proc.returncode}]\n{text}", encoding="utf-8")
        status = "succeeded" if proc.returncode == 0 else "failed"
        return RunResult(status, f"exit {proc.returncode}: {text.strip()[-600:]}", f"shell-{uuid.uuid4()}")

    # ------------------------------------------------------------------ stages
    async def run(self, only: set[str] | None = None, start_at: str | None = None) -> bool:
        started = start_at is None
        for idx, stage in enumerate(self.wf.stages):
            if stage.id == start_at:
                started = True
            if not started or (only and stage.id not in only):
                continue
            changed = self.wf.apply_exports(self.root)
            if changed:
                self.log(f"\n   workflow variables from earlier stages: {changed}")
            running = f"   [{self.elapsed()} elapsed, {self.cost_text()} so far]" if self.total_tokens else ""
            self.log(f"\n== stage {idx + 1}/{len(self.wf.stages)}: {stage.id} =={running}")
            if stage.description:
                self.log(f"   {stage.description}")
            self.ledger.sync_meta(render(self.wf.ledger, self.wf.vars, strict=False))
            try:
                instances = self.expand(stage)
            except (StageFailed, ConfigError) as e:
                self.log(f"  ! {e}")
                return False
            sem = asyncio.Semaphore(min(stage.max_parallel or self.max_parallel, self.max_parallel))
            await asyncio.gather(*(self.run_instance(i, idx, instances, sem) for i in instances))
            bad = [i for i in instances if i.state not in {"succeeded", "excluded"}
                   and not (i.spec.on_failure == "continue" and i.state == "failed")]
            self.ledger.sync_meta(render(self.wf.ledger, self.wf.vars, strict=False))
            if any(not i.skipped and i.state != "cancelled" for i in instances):
                self.upstream_ran = True
            if bad:
                self.log(f"  ! stage {stage.id} failed: " + ", ".join(f"{i.assignment}={i.state}" for i in bad))
                return False
            marker = self.root / (render(stage.marker, {**self.wf.vars, "stage": stage.id})
                                  if stage.marker else f".pipeline/{stage.id}_done")
            if marker.exists() and instances and all(i.skipped for i in instances):
                self.log(f"  = stage {stage.id} unchanged since it passed; gates not re-run")
                if not await self._approve(stage, idx, instances):
                    return False
                continue
            if stage.write_completion:
                files = render(self.wf.ledger.get("completion_files", []), self.wf.vars)
                missing = self.ledger.write_completion(files)
                if missing:
                    self.log(f"  ! cannot write completion evidence; missing {missing}")
                    return False
            ctx = {**self.wf.vars, "stage": stage.id}
            partial = any(i.skipped for i in instances)
            for g in stage.gates:
                if g.get("skip_on_partial_resume") and partial:
                    self.log(f"  - gate skipped on partial resume (a later stage's gate re-checks it): "
                             f"{json.dumps(g)[:80]}")
                    continue
                g = {k: v for k, v in g.items() if k != "skip_on_partial_resume"}
                ok, msg = gates.check(render(g, ctx), self.root, self.logs / f"stage-{stage.id}",
                                      {**os.environ, **self.var_env(ctx)})
                self.log(f"  {'✓' if ok else '✗'} gate {json.dumps(g)[:90]}: {msg[:300]}")
                if not ok:
                    return False
            if not await self._approve(stage, idx, instances):
                return False
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(utcnow() + "\n", encoding="utf-8")
        self.log(f"\nAll stages complete. {self.spend()}")
        return True

    # ------------------------------------------------------------------ author approval
    # A stage may end with an `approval:` checkpoint. The coordinator shows the author what the stage
    # produced (e.g. the experiment plan) and waits: approve, request changes (the `redo` task runs again
    # with the author's words as feedback, then the author is asked again) or stop. Decisions are kept in
    # approvals/<id>.json with the hashes of the approved files, so a resumed run asks again only when
    # those files changed. With approve=auto the checkpoint approves itself (recorded as by "auto").
    # Without a terminal the run stops and `project2paper approve` records the decision.
    def _approval_files(self, spec: dict, ctx: dict) -> dict[str, str]:
        files: dict[str, str] = {}
        for pat in _as_list(render(spec.get("files", []), ctx)):
            for p in sorted(gates._matches(self.root, str(pat))):
                files[p.relative_to(self.root).as_posix()] = sha256_file(p)
        return files

    def _approval_text(self, spec: dict, ctx: dict, files: dict[str, str]) -> str:
        text = ""
        if spec.get("show"):
            try:
                proc = subprocess.run([bash_path(), "-c", render(spec["show"], ctx)], cwd=self.root,
                                      capture_output=True, text=True, encoding="utf-8", errors="replace",
                                      timeout=300, env=shell_env({**os.environ, **self.var_env(ctx)}))
                text = (proc.stdout + ("\n" + proc.stderr if proc.returncode else "")).strip()
            except (OSError, subprocess.TimeoutExpired) as e:
                text = f"(could not build the summary: {e})"
        files_list = "\n".join(f"  {self.root / f}" for f in files)
        return (text + "\n\n" if text else "") + "Full files:\n" + files_list

    def _save_approval(self, aid: str, rec: dict) -> None:
        d = self.root / "approvals"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{aid}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (d / f"{aid}.pending.json").unlink(missing_ok=True)

    async def _approve(self, stage: StageSpec, stage_idx: int, instances: list[Instance]) -> bool:
        spec = stage.approval
        if not spec:
            return True
        ctx = {**self.wf.vars, "stage": stage.id}
        aid, title = spec["id"], spec.get("title") or spec["id"].replace("_", " ")
        if spec.get("when"):
            ok, _ = gates.check(render(spec["when"], ctx), self.root, self.logs / f"stage-{stage.id}",
                                {**os.environ, **self.var_env(ctx)})
            if not ok:
                self.log(f"  - author approval of the {title} not needed")
                return True
        path = self.root / "approvals" / f"{aid}.json"
        mode = str(self.wf.vars.get("approve", "ask")).strip().lower()
        while True:
            files = self._approval_files(spec, ctx)
            rec = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            history = rec.get("history", [])
            if rec.get("files") == files:
                if rec.get("decision") == "approved":
                    self.log(f"  ✓ {title} approved by {rec.get('by', 'the author')} ({rec.get('at', '')})")
                    return True
                if rec.get("decision") == "changes_requested" and not rec.get("applied"):
                    if not await self._apply_changes(spec, stage_idx, instances, title, rec.get("feedback", "")):
                        return False
                    rec["applied"] = True
                    self._save_approval(aid, rec)
                    continue  # show the revised version and ask again
            if mode in {"auto", "yes", "off", "false", "no"}:
                self._save_approval(aid, {"id": aid, "title": title, "decision": "approved", "by": "auto",
                                          "at": utcnow(), "files": files,
                                          "history": history + [{"decision": "approved", "by": "auto", "at": utcnow()}]})
                self.log(f"  ✓ {title} approved automatically (approve={mode})")
                return True
            text = self._approval_text(spec, ctx, files)
            question = spec.get("question") or f"Do you approve the {title}?"
            self.log(f"\n{'=' * 78}\nAUTHOR APPROVAL NEEDED: {title}\n{'=' * 78}\n{text}\n{'-' * 78}\n{question}")
            if self.ask is None:
                d = self.root / "approvals"
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{aid}.pending.json").write_text(json.dumps(
                    {"id": aid, "title": title, "question": question, "files": files, "shown": text,
                     "at": utcnow()}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                self.log(f"\n  ! Waiting for the author. Nobody is at this terminal, so the run stops here.\n"
                         f"    Approve:          project2paper approve -p {self.root} {aid}\n"
                         f"    Request changes:  project2paper approve -p {self.root} {aid} --changes \"...\"\n"
                         f"    Then run the same command again to continue.")
                return False
            while True:
                ans = (await asyncio.to_thread(
                    self.ask, "  [y] approve   [c] request changes   [n] stop here  > ")).strip().lower()
                if ans in {"y", "yes", "a", "approve", "c", "change", "changes", "n", "no", "stop", "s"}:
                    break
            if ans in {"n", "no", "stop", "s"}:
                self.log(f"  Stopped: the {title} was not approved. Edit it or run the same command again "
                         f"to be asked again; finished work is kept.")
                return False
            if ans.startswith("c"):
                self.log("  Describe the changes you want (finish with an empty line):")
                lines = []
                while True:
                    line = await asyncio.to_thread(self.ask, "  > ")
                    if not line.strip():
                        break
                    lines.append(line.rstrip())
                feedback = "\n".join(lines).strip()
                if not feedback:
                    continue
                self._save_approval(aid, {"id": aid, "title": title, "decision": "changes_requested", "by": "author",
                                          "at": utcnow(), "files": files, "feedback": feedback,
                                          "history": history + [{"decision": "changes_requested", "by": "author",
                                                                 "at": utcnow(), "feedback": feedback}]})
                continue
            note = (await asyncio.to_thread(self.ask, "  Optional note to keep with the approval (Enter to skip): ")).strip()
            entry = {"decision": "approved", "by": "author", "at": utcnow(), **({"note": note} if note else {})}
            self._save_approval(aid, {"id": aid, "title": title, **entry, "files": files, "history": history + [entry]})
            self.log(f"  ✓ {title} approved by the author")
            return True

    async def _apply_changes(self, spec: dict, stage_idx: int, instances: list[Instance], title: str,
                             feedback: str) -> bool:
        redo = spec.get("redo")
        inst = next((i for i in instances if i.spec.id == redo), None) if redo else None
        if inst is None:
            self.log(f"  ! changes were requested for the {title}, but no agent is set to redo it; edit the files "
                     f"yourself, then run again to be asked again")
            return False
        self.log(f"  ↻ {inst.assignment}: revising the {title} with the author's requested changes")
        msg = (f"The author reviewed the {title} you produced and did not approve it yet. They asked for these "
               f"changes:\n{feedback}\nRevise your outputs accordingly; everything else in your role still applies.")
        inst.skipped = False
        await self._attempts(inst, stage_idx, instances, feedback=msg)
        self.upstream_ran = True  # later stages must use the revised version
        if inst.state != "succeeded":
            self.log(f"  ! {inst.assignment} could not apply the changes ({inst.state}): {inst.summary[:300]}")
            return False
        return True

    def elapsed(self) -> str:
        return fmt_duration(time.time() - self.started)

    def cost_text(self) -> str:
        parts = []
        if self.total_cost:
            parts.append(f"${self.total_cost:.2f} reported by the provider")
        if self.total_est:
            parts.append(f"about ${self.total_est:.2f} estimated from list prices")
        if self.unpriced_tokens:
            parts.append(f"{self.unpriced_tokens:,} tokens with no known price")
        return " + ".join(parts) or "$0.00"

    def spend(self) -> str:
        return (f"Time: {self.elapsed()}. Cost: {self.cost_text()}. "
                f"Tokens: {self.total_tokens - self.total_out:,} in (cached input included), {self.total_out:,} out.")
