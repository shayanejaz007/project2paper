"""R and CLI routes of the Paper2MCP replication, end to end with the mock backend.

Route detection writes .pipeline/language.json; the engine exports ${route}, rebuilds every
specialist with the upstream route-specific role files, and the upstream verify_workflow.py
gate applies the route rules (R: .py + .R pair per module; CLI: single cli_wrapper module).
"""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from project2paper.backends import MockBackend  # noqa: E402
from project2paper.config import load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402
from test_paper2mcp_mock import TEST_FILE, TOOL_V1, TOOL_V2, WF, make_env, make_repo, scenario  # noqa: E402

R_SCRIPT = 'suppressMessages(source(file.path(Sys.getenv("P2A_R_PROJECT", "r-runtime"), "renv/activate.R")))\n'


def _module_tool(text: str, module: str) -> str:
    return text.replace("stats_mcp", f"{module}_mcp").replace('name="stats"', f'name="{module}"')


def route_scenario(project: Path, route: str) -> dict:
    sc = scenario(project)
    sel = json.loads(sc["scan"]["reports/selection.json"])
    sel["route"] = route
    if route == "cli":
        for t in sel["tutorials"]:
            t["module"] = "cli_wrapper"
    sc["route_detection"] = {".pipeline/language.json": json.dumps({"language": route, "requires_gpu": False})}
    sc["scan"] = {"reports/selection.json": json.dumps(sel),
                  "reports/tutorial-scanner-include-in-tools.json": json.dumps({"tutorials": sel["tutorials"]})}

    def implement(k):
        files = {f"src/tools/{k}.py": _module_tool(TOOL_V1, k)}
        if route == "r":
            files[f"src/r_scripts/{k}.R"] = R_SCRIPT + "cat(mean(c(1, 2, 3)))\n"
        return files

    def verify(k):
        files = {f"src/tools/{k}.py": _module_tool(TOOL_V2, k),
                 f"tests/code/{k}/test_{k}.py": TEST_FILE.replace("src/tools/stats.py", f"src/tools/{k}.py")
                 .replace("mod.stats_mcp", f"mod.{k}_mcp"),
                 f"reports/mcp-acceptance-{k}.json": sc["integrate"]["reports/mcp-acceptance-cases.json"]}
        if route == "r":
            files[f"src/r_scripts/{k}.R"] = R_SCRIPT + "cat(mean(c(1, 2, 3)))  # verified\n"
        return files

    sc["implement"], sc["verify"] = implement, verify
    return sc


@pytest.fixture()
def project(tmp_path):
    repo = make_repo(tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    make_env(proj / "mini-env")
    return repo, proj


@pytest.mark.parametrize("route", ["r", "cli"])
def test_route_detected_and_passes_upstream_gates(project, route):
    repo, proj = project
    wf = load_workflow(WF, overrides={"repo_url": str(repo)}, project_root=proj)  # route stays "auto"
    assert "# R tool implementer" not in wf.agents["tool_implementer"].system_prompt
    backend = MockBackend(scenario=route_scenario(proj, route))
    eng = Engine(wf, backend, proj, log=lambda *a: None)
    assert asyncio.run(eng.run()), (proj / "reports/workflow-validation.json").read_text(encoding="utf-8")

    # the detected route reconfigured the specialists with the upstream route role files
    marker = {"r": "# R tool implementer", "cli": "# CLI tool implementer"}[route]
    assert marker in eng.wf.agents["tool_implementer"].system_prompt
    assert eng.wf.vars["route"] == route

    state = json.loads((proj / "reports/agent-runs.json").read_text(encoding="utf-8"))
    assert state["route"] == route
    impl = [r for r in state["runs"] if r["role"] == "implementer"]
    if route == "cli":
        assert {r["task"] for r in impl} == {"cli_wrapper"}  # one shared module, one implementer
    else:
        assert any(f.startswith("src/r_scripts/") for r in impl for f in r["produced_files"])
    val = json.loads((proj / "reports/workflow-validation.json").read_text(encoding="utf-8"))
    assert val["success"] and val["through"] == "complete"


def test_r_route_requires_r_script(project):
    repo, proj = project
    wf = load_workflow(WF, overrides={"repo_url": str(repo)}, project_root=proj)
    sc = route_scenario(proj, "r")
    sc["implement"] = lambda k: {f"src/tools/{k}.py": _module_tool(TOOL_V1, k)}  # forgot the .R half
    eng = Engine(wf, MockBackend(scenario=sc), proj, log=lambda *a: None)
    assert not asyncio.run(eng.run())
    state = json.loads((proj / "reports/agent-runs.json").read_text(encoding="utf-8"))
    failed = [r for r in state["runs"] if r["role"] == "implementer" and r["status"] == "failed"]
    assert failed and "check failed" in failed[-1]["problems"][0]


def test_explicit_route_mismatch_stops_early(project):
    repo, proj = project
    wf = load_workflow(WF, overrides={"repo_url": str(repo), "route": "cli"}, project_root=proj)
    backend = MockBackend(scenario=route_scenario(proj, "r"))  # repo turns out to be R
    eng = Engine(wf, backend, proj, log=lambda *a: None)
    assert not asyncio.run(eng.run())
    assert "environment" not in backend.calls and eng.wf.vars["route"] == "cli"
