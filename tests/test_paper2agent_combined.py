"""Combined Paper2Agent workflow: nested runs + staging of verified outputs."""
import asyncio
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from project2paper.backends import MockBackend  # noqa: E402
from project2paper.config import load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402

WF = ROOT / "workflows" / "paper2agent.yaml"


def test_combine_stages_both_verified_components(tmp_path):
    proj = tmp_path / "proj"
    # verified outputs as the two nested runs leave them
    pkg = proj / "skill-work/dist/tiny-paper"
    (pkg / "references").mkdir(parents=True)
    (pkg / "SKILL.md").write_text("---\nname: tiny-paper\n---\n", encoding="utf-8")
    (pkg / "references/paper.md").write_text("# Tiny\n", encoding="utf-8")
    (proj / "skill-work/review").mkdir(parents=True)
    (proj / "skill-work/review/verification.json").write_text(json.dumps({"status": "reviewed"}), encoding="utf-8")
    (proj / "mcp-work/dist").mkdir(parents=True)
    (proj / "mcp-work/.pipeline").mkdir(parents=True)
    (proj / "mcp-work/.pipeline/delivery_done").write_text("x", encoding="utf-8")
    with zipfile.ZipFile(proj / "mcp-work/dist/mini-mcp.zip", "w") as z:
        z.writestr("mini-mcp/USAGE.md", "# usage\n")
        z.writestr("mini-mcp/src/mini_mcp.py", "print('server')\n")

    wf = load_workflow(WF, overrides={"paper": "x.pdf", "skill_name": "tiny", "repo_url": "https://x/mini"},
                       project_root=proj)
    assert wf.validate() == []
    eng = Engine(wf, MockBackend(), proj, log=lambda *a: None)
    assert asyncio.run(eng.run(only={"combine"}))
    rep = json.loads((proj / "reports/combined.json").read_text(encoding="utf-8"))
    assert rep["status"] == "complete"
    out = proj / "dist/tiny-agent"
    assert (out / "skill/tiny-paper/SKILL.md").is_file()
    assert (out / "mcp/mini-mcp/src/mini_mcp.py").is_file()


def test_nested_failure_reports_partial(tmp_path, monkeypatch):
    """A real nested project2paper run (mock backend, no scenario) fails its own gates -> combined is partial."""
    monkeypatch.setenv("PROJECT2PAPER_BACKEND", "mock")
    proj = tmp_path / "proj"
    wf = load_workflow(WF, overrides={"repo_url": str(tmp_path / "does-not-exist"), "skill_name": "x"},
                       project_root=proj)
    eng = Engine(wf, MockBackend(), proj, log=lambda *a: None)
    assert asyncio.run(eng.run())
    rep = json.loads((proj / "reports/combined.json").read_text(encoding="utf-8"))
    assert rep["status"] == "partial" and rep["components"]["mcp"]["status"] == "missing"
    assert "skill" not in rep["components"]  # not requested
