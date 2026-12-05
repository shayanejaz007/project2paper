"""Deterministic checks used as task acceptance criteria and stage gates.

Gate kinds (all string fields are templated):
  {exists: "path/or/glob"}                     at least one match, regular file(s)
  {json: path, where: "a.b", equals: X}        field equals X
  {json: path, where: "a.b", nonempty: true}   field is a non-empty list/str/dict
  {cmd: "shell command", timeout: 600}         exit status 0 (run in project root)
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .bash import bash_path, shell_env
from .config import lookup


def _matches(root: Path, pattern: str) -> list[Path]:
    if any(c in pattern for c in "*?["):
        return [p for p in root.glob(pattern) if p.is_file()]
    p = root / pattern
    return [p] if p.is_file() else []


def check(gate: dict[str, Any], root: Path, log_dir: Path | None = None,
          env: dict[str, str] | None = None) -> tuple[bool, str]:
    if "exists" in gate:
        pats = gate["exists"] if isinstance(gate["exists"], list) else [gate["exists"]]
        missing = [p for p in pats if not _matches(root, p)]
        return (not missing, "ok" if not missing else f"missing: {', '.join(missing)}")
    if "json" in gate:
        p = root / gate["json"]
        if not p.is_file():
            return False, f"missing JSON file {gate['json']}"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            return False, f"{gate['json']}: invalid JSON ({e})"
        where = gate.get("where")
        try:
            val = lookup(data, where) if where else data
        except KeyError:
            return False, f"{gate['json']}: field {where!r} missing"
        if "equals" in gate and val != gate["equals"]:
            return False, f"{gate['json']}:{where} = {val!r}, expected {gate['equals']!r}"
        if "in" in gate and val not in gate["in"]:
            return False, f"{gate['json']}:{where} = {val!r}, expected one of {gate['in']!r}"
        if gate.get("nonempty") and not val:
            return False, f"{gate['json']}:{where} is empty"
        return True, "ok"
    if "cmd" in gate:
        try:
            proc = subprocess.run([bash_path(), "-c", gate["cmd"]], cwd=root, capture_output=True, text=True,
                                  errors="replace", timeout=int(gate.get("timeout", 900)), env=shell_env(env))
        except subprocess.TimeoutExpired:
            return False, f"timed out after {gate.get('timeout', 900)}s: {gate['cmd'][:200]}"
        out = (proc.stdout + proc.stderr)[-3000:]
        if log_dir:
            log_dir.mkdir(parents=True, exist_ok=True)
            n = len(list(log_dir.glob("gate-*.log")))
            (log_dir / f"gate-{n + 1}.log").write_text(f"$ {gate['cmd']}\n[exit {proc.returncode}]\n{proc.stdout}\n{proc.stderr}", encoding="utf-8")
        return proc.returncode == 0, f"exit {proc.returncode}: {out.strip()[-800:]}"
    return False, f"unknown gate kind: {sorted(gate)}"
