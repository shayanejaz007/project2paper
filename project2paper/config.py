"""Workflow configuration: agents, stages, tasks, gates.

A workflow YAML declares *who* (agents) and *what* (tasks grouped into stages).
Every task names the agent it is assigned to; the CLI can reassign any task to
any other agent with ``--assign task=agent`` without editing the file.
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_.\-]*)((?:\|[a-z_]+)*)\}")

FILTERS = {
    "basename": lambda v: str(v).rstrip("/").split("/")[-1],
    "stem": lambda v: str(v).replace("\\", "/").rstrip("/").split("/")[-1].removesuffix(".git"),
    "lower": lambda v: str(v).lower(),
    "upper": lambda v: str(v).upper(),
    "slug": lambda v: re.sub(r"[^a-z0-9]+", "_", str(v).lower()).strip("_"),
    "json": lambda v: json.dumps(v),
}


class ConfigError(ValueError):
    pass


def lookup(ctx: dict, dotted: str) -> Any:
    cur: Any = ctx
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            raise KeyError(dotted)
    return cur


def _resolve(m: re.Match, ctx: dict, strict: bool) -> tuple[bool, Any]:
    try:
        v = lookup(ctx, m.group(1))
    except KeyError:
        if strict:
            raise ConfigError(f"unknown variable ${{{m.group(1)}}}")
        return False, m.group(0)
    for f in [x for x in m.group(2).split("|") if x]:
        if f not in FILTERS:
            raise ConfigError(f"unknown filter |{f}")
        v = FILTERS[f](v)
    return True, v


def _render_str(value: str, ctx: dict, strict: bool) -> Any:
    # innermost placeholders resolve first, so ${routes.${route}.scanner} works
    for _ in range(8):
        whole = _VAR.fullmatch(value)
        if whole:  # a value that is exactly one placeholder keeps its type (list, dict, bool...)
            ok, v = _resolve(whole, ctx, strict)
            if not ok:
                return value
            return render(v, ctx, strict) if isinstance(v, (str, list, dict)) and v != value else v

        def sub(m: re.Match) -> str:
            _, v = _resolve(m, ctx, strict)
            return v if isinstance(v, str) else (yaml.safe_dump(v).strip() if isinstance(v, (dict, list)) else str(v))
        new = _VAR.sub(sub, value)
        if new == value:
            return new
        value = new
    return value


def render(value: Any, ctx: dict, strict: bool = True) -> Any:
    """Substitute ``${a.b}`` placeholders recursively in strings/lists/dicts."""
    if isinstance(value, str):
        return _render_str(value, ctx, strict)
    if isinstance(value, list):
        return [render(v, ctx, strict) for v in value]
    if isinstance(value, dict):
        return {k: render(v, ctx, strict) for k, v in value.items()}
    return value


@dataclass
class AgentSpec:
    name: str
    role: str
    kind: str = "llm"  # llm (Claude Agent SDK session) | shell (deterministic command from task.run)
    description: str = ""
    system_prompt: str = ""
    system_prompt_file: str | list[str] | None = None
    tools: list[str] = field(default_factory=lambda: ["Read", "Write", "Edit", "Bash", "Glob", "Grep"])
    model: str | None = None
    max_turns: int | None = None
    max_budget_usd: float | None = None
    permission_mode: str = "bypassPermissions"
    effort: str | None = None
    mcp_servers: dict[str, Any] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)


@dataclass
class TaskSpec:
    id: str
    agent: str
    prompt: str = ""
    run: str | None = None  # shell command, for tasks assigned to a kind: shell agent
    stage: str = ""
    depends_on: list[str] = field(default_factory=list)
    foreach: dict[str, Any] | None = None
    owns: list[str] = field(default_factory=list)
    report: str | None = None
    expects: list[str] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    retries: int = 2
    independent_from: list[str] = field(default_factory=list)
    pairs_with: str | None = None
    on_failure: str = "stop"  # stop | exclude | continue
    exclude_kind: str = "tutorial"
    role: str | None = None  # ledger role override
    ledger_task: str | None = None  # ledger "task" field override (default: item key or "project")
    record: bool = True  # include in ledger runs
    mock: dict[str, str] = field(default_factory=dict)  # files the mock backend writes
    # typical cost of one assignment, for `project2paper plan` / run estimates:
    # {minutes, input_tokens, output_tokens, cached (share of input), fanout, max_minutes}
    estimate: dict[str, Any] = field(default_factory=dict)


@dataclass
class StageSpec:
    id: str
    tasks: list[TaskSpec]
    description: str = ""
    gates: list[dict] = field(default_factory=list)
    marker: str | None = None
    max_parallel: int | None = None
    write_completion: bool = False
    # {var: {json: path, where: field}} — after this stage, set ${var} from a file an agent wrote
    # (only when the var is unset / "auto"); agents are then rebuilt with the new value
    exports: dict[str, dict] = field(default_factory=dict)
    # author checkpoint after this stage: {id, title, question, files, show, when, redo}; see engine._approve
    approval: dict | None = None


@dataclass
class Workflow:
    name: str
    description: str
    base_dir: Path
    vars: dict[str, Any]
    var_help: dict[str, str]
    required_vars: list[str]
    agents: dict[str, AgentSpec]
    stages: list[StageSpec]
    ledger: dict[str, Any]
    preamble: str = ""
    max_parallel: int = 4
    estimate: dict[str, Any] = field(default_factory=dict)  # {scale: {time: [lo, hi], tokens: [lo, hi]}, note}
    raw_agents: dict[str, dict] = field(default_factory=dict)
    model_overrides: dict[str, str] = field(default_factory=dict)
    explicit_vars: set[str] = field(default_factory=set)

    # ------------------------------------------------------------------
    def build_agents(self) -> None:
        agents = {name: _agent(name, raw, self.base_dir, self.vars) for name, raw in self.raw_agents.items()}
        for name, model in self.model_overrides.items():
            if name not in agents:
                raise ConfigError(f"--model: unknown agent {name!r}")
            agents[name].model = model
        self.agents = agents

    def apply_exports(self, root: Path) -> dict[str, Any]:
        """Load exported vars from files already produced; returns what changed."""
        changed: dict[str, Any] = {}
        for st in self.stages:
            for var, spec in st.exports.items():
                if var in self.explicit_vars:
                    continue
                p = root / render(spec["json"], self.vars, strict=False)
                if not p.is_file():
                    continue
                try:
                    val = lookup(json.loads(p.read_text(encoding="utf-8")), spec["where"])
                except (KeyError, json.JSONDecodeError):
                    continue
                if self.vars.get(var) != val:
                    self.vars[var] = val
                    changed[var] = val
        if changed:
            self.build_agents()
        return changed

    def task(self, task_id: str) -> TaskSpec:
        for s in self.stages:
            for t in s.tasks:
                if t.id == task_id:
                    return t
        raise ConfigError(f"unknown task {task_id!r}")

    def all_tasks(self) -> list[TaskSpec]:
        return [t for s in self.stages for t in s.tasks]

    @staticmethod
    def _upstream(t: TaskSpec, stage: StageSpec) -> set[str]:
        by_id = {x.id: x for x in stage.tasks}
        seen: set[str] = set()
        todo = list(t.depends_on)
        while todo:
            d = todo.pop()
            if d in seen or d not in by_id:
                continue
            seen.add(d)
            todo.extend(by_id[d].depends_on)
        return seen

    def validate(self, allow_same_agent: bool = False) -> list[str]:
        errors: list[str] = []
        ids = [t.id for t in self.all_tasks()]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            errors.append(f"duplicate task ids: {sorted(dup)}")
        stage_of = {t.id: s.id for s in self.stages for t in s.tasks}
        order = {s.id: i for i, s in enumerate(self.stages)}
        for s in self.stages:
            for t in s.tasks:
                if t.agent not in self.agents:
                    errors.append(f"task {t.id}: agent {t.agent!r} is not defined")
                elif self.agents[t.agent].kind == "shell" and not t.run:
                    errors.append(f"task {t.id}: assigned to shell agent {t.agent!r} but has no `run` command")
                elif self.agents[t.agent].kind == "llm" and not t.prompt:
                    errors.append(f"task {t.id}: assigned to LLM agent {t.agent!r} but has no `prompt`")
                for d in t.depends_on:
                    if d not in stage_of:
                        errors.append(f"task {t.id}: depends_on unknown task {d!r}")
                    elif stage_of[d] != s.id:
                        errors.append(f"task {t.id}: depends_on {d!r} is in another stage (stages are already barriers)")
                for ref in dict.fromkeys([*t.independent_from, *([t.pairs_with] if t.pairs_with else [])]):
                    if ref not in stage_of:
                        errors.append(f"task {t.id}: references unknown task {ref!r}")
                    elif order[stage_of[ref]] > order[s.id] or (
                            order[stage_of[ref]] == order[s.id] and ref not in self._upstream(t, s)):
                        errors.append(f"task {t.id}: {ref!r} must run before it (earlier stage, or a "
                                      f"depends_on ancestor in the same stage)")
                    elif not allow_same_agent and ref in t.independent_from:
                        other = self.task(ref).agent
                        if other == t.agent:
                            errors.append(
                                f"task {t.id}: must be independent of {ref!r} but both are assigned to agent "
                                f"{t.agent!r}; assign a different agent (or pass --allow-same-agent)")
                if t.on_failure not in {"stop", "exclude", "continue"}:
                    errors.append(f"task {t.id}: on_failure must be stop|exclude|continue")
            if s.approval is not None:
                a = s.approval
                unknown = set(a) - {"id", "title", "question", "files", "show", "when", "redo"}
                if unknown:
                    errors.append(f"stage {s.id}: approval has unknown keys {sorted(unknown)}")
                if not str(a.get("id", "")).replace("_", "").isalnum():
                    errors.append(f"stage {s.id}: approval needs a snake_case `id`")
                if not a.get("files"):
                    errors.append(f"stage {s.id}: approval needs `files` (what the author approves)")
                if a.get("redo") and a["redo"] not in {t.id for t in s.tasks}:
                    errors.append(f"stage {s.id}: approval redo {a['redo']!r} is not a task of this stage")
                elif a.get("redo") and s.tasks and next(t for t in s.tasks if t.id == a["redo"]).foreach:
                    errors.append(f"stage {s.id}: approval redo {a['redo']!r} must not be a fan-out task")
        # cycle check inside stages
        for s in self.stages:
            deps = {t.id: set(t.depends_on) for t in s.tasks}
            seen: set[str] = set()
            while deps:
                ready = [k for k, v in deps.items() if not (v - seen)]
                if not ready:
                    errors.append(f"stage {s.id}: dependency cycle among {sorted(deps)}")
                    break
                for k in ready:
                    seen.add(k)
                    deps.pop(k)
        return errors


# ----------------------------------------------------------------------
def _agent(name: str, raw: dict, base: Path, ctx: dict) -> AgentSpec:
    raw = render(dict(raw), ctx, strict=False)
    for k in ("model", "effort"):
        if raw.get(k) in ("", None):
            raw.pop(k, None)
    if "role" not in raw:
        raw["role"] = name
    spec = AgentSpec(name=name, **{k: v for k, v in raw.items() if k in AgentSpec.__dataclass_fields__})
    unknown = set(raw) - set(AgentSpec.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"agent {name}: unknown keys {sorted(unknown)}")
    files = spec.system_prompt_file
    files = [files] if isinstance(files, str) else list(files or [])
    for f in [x for x in files if x]:
        p = Path(f)
        p = p if p.is_absolute() else base / p
        if not p.is_file():
            raise ConfigError(f"agent {name}: system_prompt_file not found: {p}")
        spec.system_prompt = (spec.system_prompt + "\n\n" if spec.system_prompt else "") + p.read_text(encoding="utf-8")
    spec.system_prompt = render(spec.system_prompt, ctx, strict=False)
    return spec


def load_workflow(path: str | Path, overrides: dict[str, str] | None = None,
                  assign: dict[str, str] | None = None, models: dict[str, str] | None = None,
                  project_root: Path | None = None) -> Workflow:
    path = Path(path).resolve()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    base = path.parent

    vars_: dict[str, Any] = {}
    var_help: dict[str, str] = {}
    required: list[str] = []
    for k, v in (raw.get("vars") or {}).items():
        if isinstance(v, dict) and ({"required", "default", "help"} & set(v)):
            var_help[k] = v.get("help", "")
            if v.get("required"):
                required.append(k)
            if "default" in v:
                vars_[k] = v["default"]
        else:
            vars_[k] = v
    vars_.update(overrides or {})
    vars_["workflow_dir"] = str(base)
    vars_["project_root"] = str((project_root or Path.cwd()).resolve())
    vars_.setdefault("invocation_dir", str(Path.cwd()))  # where the user ran the command (relative inputs)
    vars_.setdefault("python", sys.executable)  # interpreter running project2paper (for nested runs/helpers)
    vars_.setdefault("venv_bin", "Scripts" if sys.platform == "win32" else "bin")  # venv executables folder
    vars_.setdefault("env", dict(os.environ))
    # second pass: let vars reference other vars / builtins
    for _ in range(3):
        vars_ = {k: (render(v, vars_, strict=False) if k != "env" else v) for k, v in vars_.items()}

    defaults = raw.get("agent_defaults") or {}
    raw_agents = {name: {**defaults, **(a or {})} for name, a in (raw.get("agents") or {}).items()}

    stages: list[StageSpec] = []
    for s in raw.get("stages") or []:
        tasks = []
        for t in s.get("tasks") or []:
            unknown = set(t) - set(TaskSpec.__dataclass_fields__)
            if unknown:
                raise ConfigError(f"task {t.get('id')}: unknown keys {sorted(unknown)}")
            tasks.append(TaskSpec(stage=s["id"], **t))
        stages.append(StageSpec(
            id=s["id"], tasks=tasks, description=s.get("description", ""), gates=s.get("gates") or [],
            marker=s.get("marker"), max_parallel=s.get("max_parallel"),
            write_completion=bool(s.get("write_completion", False)), exports=s.get("exports") or {},
            approval=s.get("approval")))

    wf = Workflow(
        name=raw.get("name", path.stem), description=raw.get("description", ""), base_dir=base,
        vars=vars_, var_help=var_help, required_vars=required, agents={}, stages=stages,
        ledger=raw.get("ledger") or {}, preamble=raw.get("preamble", ""),
        max_parallel=int(raw.get("max_parallel", 4)), estimate=raw.get("estimate") or {}, raw_agents=raw_agents,
        model_overrides=dict(models or {}), explicit_vars=set(overrides or {}))
    if project_root is not None:
        wf.apply_exports(Path(project_root).resolve())
    wf.build_agents()

    for task_id, agent in (assign or {}).items():
        if agent not in wf.agents:
            raise ConfigError(f"--assign {task_id}={agent}: agent {agent!r} is not defined")
        wf.task(task_id).agent = agent
    return wf
