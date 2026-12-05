"""Time and cost estimates for a run.

Before a run: a range built from each task's measured profile in the workflow file (typical
minutes and tokens for one assignment), the number of assignments still to do, the parallelism,
and the list price of each agent's model. After you have completed runs of the same workflow with
the same models, your own history is shown next to it. It is a guide, not a quote.
"""
from __future__ import annotations

import json
import math
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import auth, pricing
from .backends import MockBackend
from .config import ConfigError, Workflow, render

HISTORY_KEEP = 20


@dataclass
class Estimate:
    assignments: int = 0
    minutes: tuple[float, float] = (0.0, 0.0)
    tokens_in: tuple[int, int] = (0, 0)
    tokens_out: tuple[int, int] = (0, 0)
    cost: tuple[float, float] | None = None
    prices: dict[str, str] = field(default_factory=dict)  # model -> price description
    unpriced: list[str] = field(default_factory=list)
    profiled: bool = False
    note: str = ""
    history: dict[str, Any] | None = None
    subscription: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    def lines(self) -> list[str]:
        out: list[str] = []
        if self.profiled and self.assignments:
            out.append(f"Estimate for this run ({self.assignments} agent assignments to do):")
            out.append(f"  Time    about {_span(self.minutes, _mins)}")
            if self.cost is not None:
                out.append(f"  Cost    about {_span(self.cost, _usd)}" +
                           (" for the models that have a known price" if self.unpriced else ""))
            if self.cost is None and not self.prices and not self.unpriced:
                out.append("  Cost    not estimated: no model is connected yet. Run `project2paper login`, or name one "
                           "with --set model=PROVIDER:MODEL")
            for model, desc in self.prices.items():
                out.append(f"          {model}: {desc}")
            for model in self.unpriced:
                out.append(f"          {model}: price unknown. Set it with `project2paper prices --set {model} IN OUT` "
                           f"(dollars per million tokens)")
            out.append(f"  Tokens  about {_span(self.tokens_in, _tok)} input (mostly cached, billed at a discount) "
                       f"and {_span(self.tokens_out, _tok)} output")
            if self.subscription:
                out.append("          With a Claude subscription, Claude Code usage counts against your plan limits "
                           "instead of being billed per token.")
            out.append("  A rough guide from measured sample runs; project size, model speed and retries move it.")
        elif self.profiled:
            out.append("Nothing left to do: every assignment is already complete.")
        else:
            out.append("No measured profile for this workflow yet, so no estimate before your first complete run.")
        if self.note:
            out.append(f"  Note: {self.note}")
        if self.history:
            h = self.history
            out.append(f"  Your {h['runs']} earlier complete run(s) of this workflow with these models: "
                       f"median {_mins(h['minutes'])}, {_usd(h['cost']) if h['cost'] else 'cost not recorded'}.")
        return out


def _mins(m: float) -> str:
    return f"{m / 60:.1f} hours" if m >= 90 else f"{max(1, round(m))} minutes"


def _usd(v: float) -> str:
    return f"${v:.2f}" if v < 10 else f"${v:.0f}"


def _tok(n: float) -> str:
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}k"


def _span(pair, fmt) -> str:
    lo, hi = fmt(pair[0]), fmt(pair[1])
    if lo == hi:
        return lo
    unit = lo.rsplit(" ", 1)[-1]
    if " " in lo and hi.endswith(" " + unit):  # "14 to 71 minutes", not "14 minutes to 71 minutes"
        lo = lo.rsplit(" ", 1)[0]
    return f"{lo} to {hi}"


def _f(v: Any, default: float) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def compute(wf: Workflow, root: Path, max_parallel: int | None = None) -> Estimate:
    from .engine import Engine

    est = Estimate(note=str(wf.estimate.get("note", "")))
    scale = wf.estimate.get("scale") or {}
    t_lo, t_hi = (scale.get("time") or [0.8, 3.0])[:2]
    k_lo, k_hi = (scale.get("tokens") or [0.7, 2.5])[:2]
    parallel = max_parallel or wf.max_parallel
    eng = Engine(wf, MockBackend(), root, log=lambda *a: None)
    est.profiled = any(t.estimate for t in wf.all_tasks())
    models = _models(wf)
    est.history = _history(wf.name, models)
    if not est.profiled:
        return est

    mins_lo = mins_hi = 0.0
    tin = tout = 0.0
    cost = 0.0
    priced_any = False
    for stage in wf.stages:
        try:
            insts = eng.expand(stage, allow_missing=True)
        except (ConfigError, Exception):  # noqa: BLE001 - an estimate must never stop a run
            continue
        levels: dict[int, list[tuple[float, float, int]]] = {}
        depth: dict[str, int] = {}
        for t in stage.tasks:
            depth[t.id] = 1 + max((depth.get(d, 0) for d in t.depends_on), default=0)
        for inst in insts:
            t = inst.spec
            agent = wf.agents[t.agent]
            if agent.kind == "shell":
                continue
            prof = render(dict(t.estimate), {**wf.vars}, strict=False) if t.estimate else {}
            count = 1
            if inst.assignment.endswith("[*]"):
                count = max(1, int(_f(prof.get("fanout"), 3)))
            else:
                prev = eng.ledger.latest_by_assignment(inst.assignment)
                if prev and eng._still_valid(prev):
                    continue
            minutes = _f(prof.get("minutes"), 2.0)
            cap = _f(prof.get("max_minutes"), 0.0)
            levels.setdefault(depth[t.id], []).append((minutes * t_lo, max(minutes * t_hi, cap), count))
            a_in, a_out = _f(prof.get("input_tokens"), 250_000) * count, _f(prof.get("output_tokens"), 8_000) * count
            cached = min(0.98, max(0.0, _f(prof.get("cached"), 0.85)))
            tin += a_in
            tout += a_out
            est.assignments += count
            name = models.get(agent.name, "")
            price = _price(name)
            if price is not None:
                priced_any = True
                cost += price.cost(round(a_in * (1 - cached)), round(a_in * cached), 0, round(a_out))
                est.prices.setdefault(name, price.describe())
            elif name and name not in est.unpriced:
                est.unpriced.append(name)
            if name.startswith("claude-code:"):
                est.subscription = True
        for items in levels.values():
            n = sum(c for _, _, c in items)
            p = max(1, min(parallel, n))
            lo = max(max(m for m, _, _ in items), sum(m * c for m, _, c in items) / p)
            hi = max(max(m for _, m, _ in items), sum(m * c for _, m, c in items) / p)
            mins_lo += lo
            mins_hi += hi
    est.minutes = (mins_lo, mins_hi)
    est.tokens_in = (int(tin * k_lo), int(tin * k_hi))
    est.tokens_out = (int(tout * k_lo), int(tout * k_hi))
    if priced_any:
        est.cost = (cost * k_lo, cost * k_hi)
    return est


def _models(wf: Workflow) -> dict[str, str]:
    out = {}
    for a in wf.agents.values():
        if a.kind == "shell":
            continue
        try:
            provider, model = auth.resolve_model(a.model)
            out[a.name] = f"{provider.name}:{model or 'default'}"
        except auth.AuthError:  # not connected yet: a "provider:model" spec can still be priced
            head = (a.model or "").split(":", 1)[0]
            out[a.name] = a.model if ":" in (a.model or "") and head in auth.BUILTIN else ""
    return out


def _price(name: str):
    if not name or ":" not in name:
        return None
    provider, model = name.split(":", 1)
    return pricing.lookup(provider, "" if model == "default" else model)


# ----------------------------------------------------------------------------- history
def _history_path() -> Path:
    return auth.home() / "history.json"


def _key(models: dict[str, str]) -> str:
    return ", ".join(sorted(set(m for m in models.values() if m))) or "unknown"


def _history(workflow: str, models: dict[str, str]) -> dict[str, Any] | None:
    try:
        runs = json.loads(_history_path().read_text(encoding="utf-8")).get(workflow, {}).get(_key(models), [])
    except (OSError, ValueError, AttributeError):
        return None
    if not runs:
        return None
    costs = [r["cost"] for r in runs if r.get("cost")]
    return {"runs": len(runs), "minutes": statistics.median(r["minutes"] for r in runs),
            "cost": statistics.median(costs) if costs else 0.0}


def record(workflow: str, models: dict[str, str], minutes: float, cost: float, tokens_in: int, tokens_out: int) -> None:
    """Remember a complete run so later estimates can show your own numbers."""
    path = _history_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        data = {}
    runs = data.setdefault(workflow, {}).setdefault(_key(models), [])
    runs.append({"when": time.strftime("%Y-%m-%d"), "minutes": round(minutes, 1), "cost": round(cost, 4),
                 "tokens_in": tokens_in, "tokens_out": tokens_out})
    del runs[:-HISTORY_KEEP]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def is_finite(est: Estimate) -> bool:
    return all(math.isfinite(x) for x in est.minutes)
