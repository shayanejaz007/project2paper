"""A provider usage limit pauses the run; it must never become a permanent exclusion of the work item."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project2paper.backends import MockBackend, limit_reached  # noqa: E402
from project2paper.config import load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402

WF = """
name: limits
agents:
  executor: {role: executor, system_prompt: "x"}
stages:
  - id: execution
    tasks:
      - id: execute
        agent: executor
        foreach: {file: selection.json, path: tutorials, key: id}
        retries: 2
        on_failure: exclude
        exclude_kind: tutorial
        owns: ["out/${key}"]
        report: reports/executed_${key}.json
        prompt: "run ${key}"
"""


class LimitedOnce(MockBackend):
    """Refuses every request with a usage-limit error while `limited` is True."""
    limited = True

    async def run(self, agent, prompt, cwd, log_path, add_dirs=None, **kw):
        if LimitedOnce.limited:
            return limit_reached("You've hit your 5-hour limit · resets 1am", "Claude Code")
        return await super().run(agent, prompt, cwd, log_path, add_dirs, **kw)


def run(tmp: Path):
    wf = load_workflow(tmp / "wf.yaml", project_root=tmp / "proj")
    eng = Engine(wf, LimitedOnce(), tmp / "proj", log=lambda *a: None)
    return asyncio.run(eng.run()), eng


def test_usage_limit_pauses_and_resume_retries(tmp_path):
    (tmp_path / "wf.yaml").write_text(WF, encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "selection.json").write_text(json.dumps({"tutorials": [{"id": "readme"}, {"id": "test"}]}), encoding="utf-8")

    LimitedOnce.limited = True
    ok, eng = run(tmp_path)
    assert not ok
    assert eng.ledger.excluded_ids() == set()  # paused, not excluded
    assert all(r["status"] == "blocked" for r in eng.ledger.all_runs)
    assert len(eng.ledger.all_runs) == 2  # a limit is not retried into: one attempt per item

    LimitedOnce.limited = False  # the limit resets; the same command resumes
    ok, eng = run(tmp_path)
    assert ok
    assert {r["assignment"] for r in eng.ledger.all_runs if r["status"] == "succeeded"} == \
        {"execute[readme]", "execute[test]"}


def test_old_limit_exclusions_are_cleared_on_resume(tmp_path):
    (tmp_path / "wf.yaml").write_text(WF, encoding="utf-8")
    proj = tmp_path / "proj"
    (proj / "reports").mkdir(parents=True)
    (proj / "selection.json").write_text(json.dumps({"tutorials": [{"id": "readme"}]}), encoding="utf-8")
    (proj / "reports" / "executed_readme.json").write_text("{}", encoding="utf-8")
    (proj / "reports" / "agent-runs.json").write_text(json.dumps({
        "schema_version": 1, "runs": [], "other_runs": [],
        "exclusions": [{"kind": "tutorial", "id": "readme", "at": "x", "report": "reports/executed_readme.json",
                        "reason": "agent reported blocked: Claude Code has stopped accepting requests for now (...)"}]}), encoding="utf-8")
    LimitedOnce.limited = False
    ok, eng = run(tmp_path)
    assert ok
    assert eng.ledger.latest_by_assignment("execute[readme]")["status"] == "succeeded"
