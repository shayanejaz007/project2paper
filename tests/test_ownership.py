"""The coordinator enforces exclusive file ownership after the fact, not only in the prompt."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project2paper.backends import MockBackend  # noqa: E402
from project2paper.config import load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402

WF = """
name: ownership
agents:
  worker: {role: implementer, system_prompt: "x"}
stages:
  - id: one
    tasks:
      - {id: env, agent: worker, owns: [reports/requirements.txt], expects: [reports/requirements.txt], prompt: "x"}
  - id: two
    tasks:
      - {id: later, agent: worker, retries: 1, owns: [out/later.txt], expects: [out/later.txt], prompt: "x"}
"""


def run(tmp: Path, scenario: dict):
    (tmp / "wf.yaml").write_text(WF, encoding="utf-8")
    proj = tmp / "proj"
    proj.mkdir()
    wf = load_workflow(tmp / "wf.yaml", project_root=proj)
    backend = MockBackend(scenario=scenario)
    eng = Engine(wf, backend, proj, log=lambda *a: None)
    return asyncio.run(eng.run()), eng


def test_writing_another_assignments_file_fails_the_assignment(tmp_path):
    ok, eng = run(tmp_path, {"later": {"reports/requirements.txt": "pkg==1\nwpca==0.1\n"}})
    assert not ok
    rec = eng.ledger.latest_by_assignment("later")
    assert rec["status"] == "failed"
    assert any("ownership violated: modified reports/requirements.txt" in p and "env" in p for p in rec["problems"])
    # the retry is still caught although the file already differed when it started
    assert sum(1 for r in eng.ledger.all_runs if r.get("assignment") == "later") == 2


def test_staying_inside_ownership_passes(tmp_path):
    ok, eng = run(tmp_path, {})
    assert ok
    assert eng.ledger.latest_by_assignment("later")["problems"] == []
