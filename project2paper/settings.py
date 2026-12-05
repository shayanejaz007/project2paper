"""Settings file: the model and other run options in one place, so you need not repeat them as flags.

Files read, later ones overriding earlier ones:
  1. ~/.project2paper/config.yaml      your defaults for every project      (`project2paper config init --global`)
  2. ./project2paper.yaml              this folder's settings              (`project2paper config init`)
     or the file named by --config / PROJECT2PAPER_CONFIG instead of ./project2paper.yaml
Command-line flags override both. Inside a file, a `workflows: {NAME: {...}}` block overrides the
top-level settings for that workflow only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import auth

FILE_NAME = "project2paper.yaml"
SCALARS = {"model": str, "provider": str, "max_usd": float, "max_tokens": int, "max_parallel": int,
           "output_dir": str, "verbose": bool}
MAPS = ("models", "set", "assign")
KEYS = set(SCALARS) | set(MAPS)


class SettingsError(Exception):
    pass


@dataclass
class Settings:
    files: list[Path] = field(default_factory=list)
    values: dict[str, Any] = field(default_factory=dict)       # scalar settings
    maps: dict[str, dict[str, str]] = field(default_factory=lambda: {k: {} for k in MAPS})
    strict: dict[str, set[str]] = field(default_factory=lambda: {k: set() for k in MAPS})  # workflow-specific keys
    source: dict[str, str] = field(default_factory=dict)       # "model" / "set.venue" -> file it came from

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, default)


def user_file() -> Path:
    return auth.home() / "config.yaml"


def project_file(explicit: str | None = None) -> Path | None:
    name = explicit or os.environ.get("PROJECT2PAPER_CONFIG")
    if name:
        p = Path(name).expanduser()
        if not p.is_file():
            raise SettingsError(f"settings file not found: {p}")
        return p
    p = Path.cwd() / FILE_NAME
    if p.is_file():
        return p
    old = Path.cwd() / "agentforge.yaml"  # the file's name before the tool was renamed
    return old if old.is_file() else None


def _read(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise SettingsError(f"{path}: not valid YAML:\n{e}")
    if not isinstance(data, dict):
        raise SettingsError(f"{path}: expected `key: value` lines at the top level")
    return data


def _check_block(block: dict, where: str) -> None:
    unknown = set(block) - KEYS - {"workflows"}
    if unknown:
        raise SettingsError(f"{where}: unknown setting(s) {', '.join(sorted(unknown))}. "
                            f"Known: {', '.join(sorted(KEYS | {'workflows'}))}")
    for k in MAPS:
        if block.get(k) is not None and not isinstance(block[k], dict):
            raise SettingsError(f"{where}: `{k}` must be a list of `name: value` lines under it")


def _scalar(key: str, value: Any, where: str) -> Any:
    kind = SCALARS[key]
    if value is None or value == "":
        return None
    try:
        if kind is bool:
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in ("1", "true", "yes", "on")
        return kind(value)
    except (TypeError, ValueError):
        raise SettingsError(f"{where}: `{key}` should be a {kind.__name__}, got {value!r}")


def _text(v: Any) -> str:
    if isinstance(v, bool):  # YAML reads on/off/yes/no as booleans
        return "true" if v else "false"
    return "" if v is None else str(v)


def load(workflow: str | None = None, explicit: str | None = None) -> Settings:
    """Merge the user file and the project file; `workflow` selects its `workflows:` block."""
    s = Settings()
    files = [f for f in (user_file(), project_file(explicit)) if f and f.is_file()]
    for path in files:
        data = _read(path)
        _check_block(data, str(path))
        blocks: list[tuple[dict, bool]] = [(data, False)]
        per_wf = data.get("workflows") or {}
        if not isinstance(per_wf, dict):
            raise SettingsError(f"{path}: `workflows` must hold one block per workflow name")
        for name, block in per_wf.items():
            if not isinstance(block, dict):
                raise SettingsError(f"{path}: workflows.{name} must hold settings")
            _check_block(block, f"{path}: workflows.{name}")
            if "workflows" in block:
                raise SettingsError(f"{path}: workflows.{name} cannot contain another `workflows` block")
        if workflow and isinstance(per_wf.get(workflow), dict):
            blocks.append((per_wf[workflow], True))
        for block, specific in blocks:
            where = f"{path.name}" + (f" (workflows.{workflow})" if specific else "")
            for key in SCALARS:
                if key in block:
                    s.values[key] = _scalar(key, block[key], where)
                    s.source[key] = where
            for key in MAPS:
                for name, value in (block.get(key) or {}).items():
                    s.maps[key][str(name)] = _text(value)
                    s.source[f"{key}.{name}"] = where
                    (s.strict[key].add if specific else s.strict[key].discard)(str(name))
        s.files.append(path)
    return s


# ----------------------------------------------------------------------------- applying to a command
def declared(workflow_path: str) -> tuple[set[str], set[str], set[str]]:
    """(variables, agents, tasks) a workflow defines, read without rendering it."""
    raw = yaml.safe_load(Path(workflow_path).read_text(encoding="utf-8")) or {}
    tasks = {t.get("id") for st in raw.get("stages") or [] for t in (st.get("tasks") or []) if isinstance(t, dict)}
    return set(raw.get("vars") or {}), set(raw.get("agents") or {}), {t for t in tasks if t}


def apply(s: Settings, args: Any, workflow_path: str) -> None:
    """Fill in what the command line left out. Flags always win."""
    variables, agents, tasks = declared(workflow_path)
    known = {"set": variables, "models": agents, "assign": tasks}
    what = {"set": "variable", "models": "agent", "assign": "task"}
    flag = {"set": "set", "models": "model", "assign": "assign"}
    for key in MAPS:
        given = {it.split("=", 1)[0].strip() for it in (getattr(args, flag[key], None) or []) if "=" in it}
        extra = []
        for name, value in s.maps[key].items():
            if name not in known[key]:
                if name in s.strict[key]:  # only an error where the block names this workflow
                    raise SettingsError(f"{s.source[f'{key}.{name}']}: {key}.{name}: this workflow has no "
                                        f"{what[key]} named {name!r}")
                continue  # a top-level setting meant for other workflows
            if name not in given:
                extra.append(f"{name}={value}")
        if extra:
            setattr(args, flag[key], extra + list(getattr(args, flag[key], None) or []))
    model = s.get("model")
    if model:
        has_model_var = "model" in variables
        given_vars = {it.split("=", 1)[0].strip() for it in (args.set or [])}
        if has_model_var and "model" not in given_vars:
            args.set = [f"model={model}"] + list(args.set or [])
        args.default_model = model  # agents still without a model after loading get this one
    for key, attr in (("max_usd", "max_usd"), ("max_tokens", "max_tokens"), ("max_parallel", "max_parallel")):
        if hasattr(args, attr) and getattr(args, attr) is None and s.get(key) is not None:
            setattr(args, attr, s.get(key))
    if hasattr(args, "verbose") and not args.verbose and s.get("verbose"):
        args.verbose = True
    if not getattr(args, "provider", None) and s.get("provider") and not os.environ.get("PROJECT2PAPER_PROVIDER"):
        args.provider = s.get("provider")
    if not getattr(args, "project", None) and s.get("output_dir"):
        args.project = s.get("output_dir")


TEMPLATE = """\
# project2paper settings. Every line is optional; delete what you do not need.
# Flags on the command line override this file, and this file overrides ~/.project2paper/config.yaml.
# Check what applies with:  project2paper config show WORKFLOW

# Model for every agent, written provider:model. Connected providers: `project2paper auth`;
# model ids: `project2paper models PROVIDER`. Leave empty to use your default provider's default model.
model: ""
#   examples:  openrouter:anthropic/claude-sonnet-5-5   anthropic:claude-opus-5-5
#              openai:gpt-5   google:gemini-2.5-pro   claude-code:claude-haiku-5-5

# Provider to use when `model` is empty (instead of the default saved by `project2paper login`).
provider: ""

# A different model for particular agents. Agent names: `project2paper agents WORKFLOW`.
models:
  # peer_reviewer: openai:gpt-5        # a reviewer from another model family catches different mistakes
  # fact_checker: openai:gpt-5

# Limits. A run stops cleanly when it reaches either cap; run it again to continue.
max_usd:          # e.g. 15  (dollars, reported or estimated from list prices)
max_tokens:       # e.g. 20000000
max_parallel: 4   # agents working at the same time

verbose: false    # stream each agent's text and tool calls

# Workflow inputs, the same as --set NAME=VALUE. Names a workflow does not have are ignored here.
set:
  # authors: "Your Name"

# Settings for one workflow only. They override the ones above for that workflow.
workflows:
  project2paper:
    # output_dir: runs/my-paper     # lets you leave out -p
    set:
      # project: ../my-project      # relative paths are relative to where you run project2paper
      # notes: "what the contribution is and what to emphasise"
      venue: "a general computer-science venue, about 8 pages"
      lit_search: on                # off = cite only the papers in your .bib
      # bib: refs.bib
      experiments: run              # run | existing | none
      experiment_minutes: 20
      max_experiments: 6
      max_topics: 6
      ai_disclosure: true
      # contact_email: you@example.com   # OpenAlex's faster lane; optional
    models:
      # abstract_writer: anthropic:claude-opus-5-5
    # max_usd: 15
"""


def init(path: Path, force: bool = False) -> Path:
    if path.exists() and not force:
        raise SettingsError(f"{path} already exists (use --force to replace it)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE, encoding="utf-8")
    return path
