"""Paper2Skill end to end: simulated reviewers, REAL upstream paper_bundle.py (prepare, extract,
review-aid, build --require-reviewed, verify --strict) on a synthetic 5-page PDF.

Needs `uv` (the upstream scripts declare their own pinned deps); skipped otherwise.
"""
import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from project2paper.backends import MockBackend  # noqa: E402
from project2paper.config import load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("uv") is None, reason="uv not installed")

MAKE_PDF = '''
import sys, pymupdf
doc = pymupdf.open()
for i in range(1, 6):
    p = doc.new_page()
    p.insert_text((72, 72), f"Results part {i}", fontsize=14)
    p.insert_text((72, 110), f"We measured {i * 7} samples and the mean effect was 0.{i}2.", fontsize=10)
doc.save(sys.argv[1])
'''


def make_pdf(path: Path) -> None:
    script = path.parent / "make_pdf.py"
    script.write_text(MAKE_PDF, encoding="utf-8")
    subprocess.run(["uv", "run", "-q", "--with", "pymupdf==1.28.2", "python", str(script), str(path)], check=True)


def scenario(proj: Path) -> dict:
    def review(key):
        item = next(i for i in json.loads((proj / "review/assignments.json").read_text(encoding="utf-8"))["assignments"]
                    if i["id"] == key)
        out = {}
        for p in item["pages"]:
            page = json.loads((proj / p).read_text(encoding="utf-8"))
            page.update(reviewed=True, review_notes="Checked reading order and numbers against the preview.")
            out[p] = json.dumps(page, indent=2)
        out[f"review/reports/pages-{key}.json"] = json.dumps({"pages": item["pages"], "proposed_shared_changes": []})
        return out

    def merge(_):
        b = json.loads((proj / "review/bundle.json").read_text(encoding="utf-8"))
        for s in b["sources"]:
            s.update(reviewed=True, review_notes="All pages reviewed by page reviewers.")
        return {"review/bundle.json": json.dumps(b, indent=2), "review/reports/merge.md": "merged\n"}

    return {
        "route_sources": {"review/reports/route-sources.md": "main pdf routed\n"},
        "review_pages": review,
        "merge_reviews": merge,
        "check_package": {"review/verification/independent-check.json": json.dumps({"findings": [], "pass": True})},
        "repair": {"review/verification/repairs.json": json.dumps({"changed": [], "rejected": []})},
        "recheck": {"review/verification/recheck.json": json.dumps({"pass": True, "checked": []})},
        "retrieval_check": {"reports/retrieval-check.md": "Q: samples in part 3? A: 21 (references/paper.md)\n"},
    }


def test_paper2skill_real_builder(tmp_path):
    pdf = tmp_path / "inputs" / "tiny-results.pdf"
    pdf.parent.mkdir()
    make_pdf(pdf)
    proj = tmp_path / "proj"
    wf = load_workflow(ROOT / "workflows/paper2skill.yaml",
                       overrides={"paper": str(pdf), "skill_name": "tiny", "title": "Tiny Results: a 'quoted' title",
                                  "pages_per_reviewer": "2"},
                       project_root=proj)
    assert wf.validate() == []
    backend = MockBackend(scenario=scenario(proj))
    eng = Engine(wf, backend, proj, log=print)
    assert asyncio.run(eng.run())

    # 5 pages / 2 per reviewer -> 3 parallel reviewer assignments
    assert sorted(c for c in backend.calls if c.startswith("review_pages[")) == [
        "review_pages[s001_tiny_results_p0001_0002]", "review_pages[s001_tiny_results_p0003_0004]",
        "review_pages[s001_tiny_results_p0005_0005]"]
    pkg = proj / "dist/tiny-paper"
    assert (pkg / "SKILL.md").exists()
    assert "21 samples" in (pkg / "references/paper.md").read_text(encoding="utf-8")
    assert json.loads((proj / "review/verification.json").read_text(encoding="utf-8"))["status"] == "reviewed"
    assert "'quoted'" in (pkg / "SKILL.md").read_text(encoding="utf-8") or "quoted" in (pkg / "references/paper.md").read_text(encoding="utf-8")
