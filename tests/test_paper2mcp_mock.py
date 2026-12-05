"""End-to-end test of the Paper2MCP replication with the mock backend.

No API calls: each agent assignment is simulated by writing the files that agent
is expected to produce. Everything else is real — workspace shell steps, git
clone, fan-out, ownership, retries/report archiving, exclusions, verifier
independence, pytest checks, and the *upstream* verify_workflow.py gates.
"""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from project2paper.backends import MockBackend  # noqa: E402
from project2paper.config import load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402

WF = ROOT / "workflows" / "paper2mcp.yaml"

TOOL_V1 = '''"""Tools extracted from mini/tutorials/basic.py."""
from typing import Annotated
from fastmcp import FastMCP

REFERENCE = "https://example.org/mini/tutorials/basic.py"
stats_mcp = FastMCP(name="stats")


@stats_mcp.tool()
def mini_compute_mean(values: Annotated[list[float], "Numbers to average"]) -> dict:
    """Compute the arithmetic mean with mini.stats.mean.
    Input is a list of numbers -> output is the mean."""
    return {"message": "ok", "reference": REFERENCE, "artifacts": [], "mean": sum(values) / len(values)}
'''
TOOL_V2 = TOOL_V1.replace('"message": "ok"', '"message": "mean computed"')  # simulated verifier repair

TEST_FILE = '''import asyncio, importlib.util, pathlib
from fastmcp import Client

ROOT = pathlib.Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("stats_tool", ROOT / "src/tools/stats.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)


def test_mean():
    async def go():
        async with Client(mod.stats_mcp) as c:
            r = await c.call_tool("mini_compute_mean", {"values": [1, 2, 3]})
            return r.data
    assert asyncio.run(go())["mean"] == 2
'''


def make_env(path: Path) -> None:
    """Stand-in for the environment manager's project env: a venv that can import what this
    interpreter can (fastmcp, pytest), wherever those happen to be installed."""
    import site
    subprocess.run([sys.executable, "-m", "venv", str(path)], check=True)
    target = next(iter(list(path.glob("lib/python*/site-packages")) + list(path.glob("Lib/site-packages"))))
    # addsitedir (not bare paths) so the host's own .pth files run too, e.g. pywin32's on Windows
    dirs = site.getsitepackages() + [site.getusersitepackages()]
    (target / "_host_packages.pth").write_text(f"import site; [site.addsitedir(p) for p in {dirs!r}]\n", encoding="utf-8")


def make_repo(tmp: Path) -> Path:
    repo = tmp / "src_repos" / "mini"
    (repo / "mini").mkdir(parents=True)
    (repo / "tutorials").mkdir()
    (repo / "mini" / "__init__.py").write_text("def mean(x):\n    return sum(x) / len(x)\n", encoding="utf-8")
    for name in ("basic", "advanced", "io_demo"):
        (repo / "tutorials" / f"{name}.py").write_text(f"# tutorial {name}\nimport mini\nprint(mini.mean([1,2,3]))\n", encoding="utf-8")
    subprocess.run("git init -q && git add -A && git -c user.email=t@t -c user.name=t commit -qm init",
                   shell=True, cwd=repo, check=True)
    return repo


def scenario(project: Path):
    sel = {"route": "python", "tutorials": [
        {"id": "basic", "module": "stats", "source": "repo/mini/tutorials/basic.py", "tools": ["mini_compute_mean"]},
        {"id": "advanced", "module": "stats", "source": "repo/mini/tutorials/advanced.py", "tools": []},
        {"id": "io_demo", "module": "io", "source": "repo/mini/tutorials/io_demo.py", "tools": ["mini_read"]},
    ]}
    cases = [{"name": "mean-ref", "tool": "mini_compute_mean", "arguments": {"values": [1, 2, 3]},
              "required_inputs": ["values"], "expected_subset": {"mean": 2.0}}]

    def runtime_report(py):
        return json.dumps({"success": True, "mode": "calls", "require_all_tools": True,
                           "expected": ["mini_compute_mean"], "actual": ["mini_compute_mean"],
                           "missing": [], "unexpected": [], "server": "src/mini_mcp.py", "python": py,
                           "cases": [{"name": "mean-ref", "tool": "mini_compute_mean", "success": True}]})

    return {
        "route_detection": {".pipeline/language.json": json.dumps({"language": "python", "requires_gpu": False})},
        "environment": {"reports/environment-requirements.txt": "fastmcp\n", "reports/python-version.txt": "3.x\n"},
        "scan": {"reports/selection.json": json.dumps(sel),
                 "reports/tutorial-scanner-include-in-tools.json": json.dumps({"tutorials": sel["tutorials"]})},
        "review_selection": {"reports/selection-review.json": json.dumps({"approved": True, "notes": "ok"})},
        "execute": lambda k: {f"notebooks/{k}/reference.json": json.dumps({"mean": 2.0, "id": k})},
        "implement": lambda k: {f"src/tools/{k}.py": TOOL_V1},
        "verify": lambda k: {f"src/tools/{k}.py": TOOL_V2, f"tests/code/{k}/test_{k}.py": TEST_FILE,
                             f"reports/mcp-acceptance-{k}.json": json.dumps(cases)},
        "integrate": {"src/mini_mcp.py": "from tools.stats import stats_mcp as mcp\n",
                      "reports/expected-mcp-tools.json": json.dumps(["mini_compute_mean"]),
                      "reports/mcp-acceptance-cases.json": json.dumps(cases),
                      "reports/mcp-project-environment.json": runtime_report(f"{project}/mini-env/bin/python")},
        "runtime": {"src/requirements.txt": "fastmcp\n",
                    "reports/mcp-clean-environment.json": runtime_report(f"{project}/tmp/clean-env/bin/python")},
        "package": {"USAGE.md": "# mini MCP\n", "dist/mini-mcp.zip": "zip-bytes"},
        "accept_delivery": {"reports/delivery-validation.json": json.dumps({"success": True})},
    }


@pytest.fixture()
def project(tmp_path):
    repo = make_repo(tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    # the environment manager would build this; the mock cannot create executables
    make_env(proj / "mini-env")
    return repo, proj


def run(wf, proj, backend):
    eng = Engine(wf, backend, proj, log=lambda *a: None)
    return asyncio.run(eng.run()), eng


def test_full_pipeline_passes_upstream_gates(project):
    repo, proj = project
    wf = load_workflow(WF, overrides={"repo_url": str(repo)}, project_root=proj)
    assert wf.validate() == []
    backend = MockBackend(scenario=scenario(proj),
                          fail={"execute[io_demo]": 99,     # never succeeds -> explicit exclusion
                                "implement[stats]": 1})     # one rejected attempt -> retry + archived report
    ok, eng = run(wf, proj, backend)
    assert ok, (proj / "reports" / "workflow-validation.json").read_text(encoding="utf-8")

    state = json.loads((proj / "reports/agent-runs.json").read_text(encoding="utf-8"))
    # fan-out: two executors ran for active tutorials, io module never implemented
    assert "implement[io]" not in backend.calls
    assert [e["id"] for e in state["exclusions"]] == ["io_demo"]
    # retry produced an archived, still-hash-valid report
    impl = [r for r in state["runs"] if r["role"] == "implementer"]
    assert [r["status"] for r in impl] == ["failed", "succeeded"]
    assert impl[0]["report"].startswith("reports/archive/")
    # verifier is independent and covers the repaired file
    ver = next(r for r in state["runs"] if r["role"] == "verifier")
    assert ver["agent_id"] not in {r["agent_id"] for r in impl}
    assert ver["implementation_run_id"] == impl[1]["id"]
    assert "src/tools/stats.py" in ver["tested_files"]
    # the upstream gate accepted the complete run
    val = json.loads((proj / "reports/workflow-validation.json").read_text(encoding="utf-8"))
    assert val["success"] and val["through"] == "complete" and val["exposed_tools"] == ["mini_compute_mean"]
    assert (proj / ".pipeline/delivery_done").exists()


def test_resume_skips_verified_work(project):
    repo, proj = project
    wf = load_workflow(WF, overrides={"repo_url": str(repo)}, project_root=proj)
    sc = scenario(proj)
    ok, _ = run(wf, proj, MockBackend(scenario=sc))
    assert ok
    second = MockBackend(scenario=sc)
    ok, _ = run(wf, proj, second)
    assert ok and second.calls == []  # nothing re-run: hashes (incl. verifier repairs) still match

    # a manual edit to a verified tool has no valid owner: implement + verify for that module re-run,
    # upstream selection/execution is untouched, and the final upstream gates pass again
    (proj / "src/tools/stats.py").write_text(TOOL_V2 + "\n# manual edit\n", encoding="utf-8")
    third = MockBackend(scenario=sc)
    ok, _ = run(wf, proj, third)
    assert ok
    # every verifier re-runs: upstream requires all verification to start after the latest implementation
    assert set(third.calls) == {"implement[stats]", "verify[stats]", "verify[io]", "integrate", "runtime",
                                "package", "accept_delivery"}
    val = json.loads((proj / "reports/workflow-validation.json").read_text(encoding="utf-8"))
    assert val["success"] and val["through"] == "complete"


def test_reassignment_and_independence(project):
    repo, proj = project
    wf = load_workflow(WF, overrides={"repo_url": str(repo)}, project_root=proj,
                       assign={"verify": "tool_implementer"})
    assert any("must be independent" in e for e in wf.validate())
    wf = load_workflow(WF, overrides={"repo_url": str(repo)}, project_root=proj,
                       assign={"review_selection": "delivery_verifier"}, models={"test_verifier": "claude-opus-4-1"})
    assert wf.validate() == []
    assert wf.task("review_selection").agent == "delivery_verifier"
    assert wf.agents["test_verifier"].model == "claude-opus-4-1"


def test_generic_codebase_audit_workflow(tmp_path):
    repo = make_repo(tmp_path)
    proj = tmp_path / "audit"
    wf = load_workflow(ROOT / "workflows" / "codebase_audit.yaml", overrides={"repo_url": str(repo)},
                       project_root=proj, assign={"quality_review": "security_reviewer"})
    assert wf.validate() == []
    mods = {"modules": [{"id": "core", "paths": ["repo/mini/mini"]}, {"id": "docs", "paths": ["repo/mini/tutorials"]}]}
    backend = MockBackend(scenario={
        "map": {"reports/modules.json": json.dumps(mods)},
        "qa": lambda k: {f"qa/{k}/verdict.json": json.dumps({"decision": "accept"})},
    })
    ok, _ = run(wf, proj, backend)
    assert ok
    # two different specialist tasks fanned out over the same modules, then fresh verifiers
    for k in ("core", "docs"):
        for t in ("security_review", "quality_review", "patch", "qa"):
            assert f"{t}[{k}]" in backend.calls
    assert (proj / "AUDIT_REPORT.md").exists()
