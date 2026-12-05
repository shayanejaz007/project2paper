"""Run ledger: one record per agent attempt, with hashes and ownership.

The on-disk shape follows Paper2Agent's "workflow state, schema 1"
(reports/agent-runs.json) so the upstream ``verify_workflow.py`` gate can audit
runs produced by this engine. Extra fields (cost, agent name, session) are
additive and ignored by that checker.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_digest(root: Path) -> str:
    """Same algorithm as Paper2Agent's verify_workflow.tree_digest."""
    entries = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in [*filenames, *[d for d in dirnames if (Path(dirpath) / d).is_symlink()]]:
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                entries.append([rel, "symlink", os.readlink(p)])
            elif p.is_file():
                entries.append([rel, "file", sha256_file(p)])
    entries.sort()
    data = json.dumps(entries, ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


class Ledger:
    def __init__(self, project_root: Path, rel_path: str = "reports/agent-runs.json"):
        self.root = project_root
        self.path = project_root / rel_path
        self.state: dict[str, Any] = {"schema_version": 1, "runs": [], "exclusions": [], "other_runs": []}
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
            for k in ("runs", "exclusions", "other_runs"):
                self.state.setdefault(k, [])

    # -- persistence -----------------------------------------------------
    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        # Windows refuses to replace a file another process has open for a moment (a concurrent reader, an
        # antivirus scan, the indexer); retry briefly instead of losing the ledger update
        for wait in (0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 0):
            try:
                tmp.replace(self.path)
                return
            except PermissionError:
                if not wait:
                    raise
                time.sleep(wait)

    def rel(self, p: Path | str) -> str:
        p = Path(p)
        p = p if p.is_absolute() else self.root / p
        return p.resolve().relative_to(self.root.resolve()).as_posix()

    def hash_paths(self, paths: list[str], exclude: set[str] = frozenset()) -> dict[str, str]:
        """Hash every regular file named by ``paths`` (files or directories)."""
        out: dict[str, str] = {}
        for rel in paths:
            p = self.root / rel
            if any(c in rel for c in "*?["):
                files = sorted(x for x in self.root.glob(rel) if x.is_file() and not x.is_symlink())
            elif p.is_file():
                files = [p]
            elif p.is_dir():
                files = sorted(x for x in p.rglob("*") if x.is_file() and not x.is_symlink())
            else:
                continue
            for f in files:
                r = self.rel(f)
                if r not in exclude:
                    out[r] = sha256_file(f)
        return out

    # -- runs -------------------------------------------------------------
    @property
    def runs(self) -> list[dict]:
        """Role-audited runs (schema-1 roles)."""
        return self.state["runs"]

    @property
    def all_runs(self) -> list[dict]:
        return self.state["runs"] + self.state["other_runs"]

    def next_attempt_id(self, base: str) -> str:
        n = sum(1 for r in self.all_runs if r["id"].startswith(base + "-attempt-")) + 1
        return f"{base}-attempt-{n}"

    def latest(self, role: str, task: str, key: str | None = None) -> dict | None:
        cands = [r for r in self.runs if r["role"] == role and r["task"] == task
                 and (key is None or r.get("assignment") == key)]
        return max(cands, key=lambda r: r["started_at"]) if cands else None

    def latest_by_assignment(self, assignment: str) -> dict | None:
        cands = [r for r in self.all_runs if r.get("assignment") == assignment]
        return max(cands, key=lambda r: r["started_at"]) if cands else None

    def sessions_for(self, assignment_prefix: str) -> set[str]:
        return {r["agent_id"] for r in self.all_runs
                if r.get("assignment", "").split("[")[0] == assignment_prefix}

    def start(self, record: dict, audited: bool = True) -> dict:
        self.state["runs" if audited else "other_runs"].append(record)
        self.save()
        return record

    def archive_report(self, record: dict) -> None:
        """Move a fixed-path report aside before a retry overwrites it."""
        rep = record.get("report")
        if not rep:
            return
        src = self.root / rep
        if not src.exists():
            return
        dst = self.root / "reports" / "archive" / record["id"] / Path(rep).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        assert sha256_file(dst) == record.get("report_sha256", sha256_file(dst))
        new_rel = self.rel(dst)
        record["owned_paths"] = [new_rel if p == rep else p for p in record["owned_paths"]]
        if new_rel not in record["owned_paths"]:
            record["owned_paths"].append(new_rel)
        record["report"] = new_rel
        self.save()

    def exclude(self, kind: str, ident: str, reason: str, report: str) -> None:
        self.state["exclusions"] = [e for e in self.state["exclusions"]
                                    if not (e["kind"] == kind and e["id"] == ident)]
        self.state["exclusions"].append({
            "kind": kind, "id": ident, "reason": reason, "at": utcnow(),
            "report": report, "report_sha256": sha256_file(self.root / report)})
        self.save()

    def excluded_ids(self) -> set[str]:
        return {e["id"] for e in self.state["exclusions"]}

    # -- metadata -----------------------------------------------------------
    def sync_meta(self, cfg: dict) -> None:
        """Fill repository / route / tutorials from config + agent selection file."""
        repo = cfg.get("repository")
        if repo and repo.get("path") and (self.root / repo["path"]).exists():
            rp = self.root / repo["path"]
            entry: dict[str, Any] = {"url": repo.get("url", repo["path"])}
            try:
                commit = subprocess.run(["git", "-C", str(rp), "rev-parse", "HEAD"], capture_output=True,
                                        text=True, check=True).stdout.strip()
                entry["commit"] = commit
            except Exception:
                entry["source_tree"] = {"path": self.rel(rp), "sha256": tree_digest(rp)}
            self.state["repository"] = entry
        meta_file = cfg.get("meta_from")
        if meta_file and (self.root / meta_file).exists():
            meta = json.loads((self.root / meta_file).read_text(encoding="utf-8"))
            for key in cfg.get("meta_keys", ["route", "tutorials"]):
                if key in meta:
                    self.state[key] = meta[key]
            for t in self.state.get("tutorials", []):
                src = self.root / t.get("source", "")
                if t.get("source") and src.is_file():
                    t["sha256"] = sha256_file(src)  # computed, never trusted from the agent
        self.save()

    def write_completion(self, files: list[str]) -> list[str]:
        missing = [f for f in files if not (self.root / f).is_file()]
        if missing:
            return missing
        self.state["completion"] = {"finished_at": utcnow(),
                                    "files": {f: sha256_file(self.root / f) for f in files}}
        self.save()
        return []
