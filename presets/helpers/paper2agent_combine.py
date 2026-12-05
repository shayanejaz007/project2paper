"""Stage verified Paper2Skill and Paper2MCP outputs into dist/<project>-agent/ (upstream paper2agent SKILL.md).

dist/<project>-agent/
├── skill/<paper-name>/            (copied from the paper2skill run's dist/)
└── mcp/<repository-name>-mcp/     (extracted from the verified ZIP, files checked unchanged)

Writes reports/combined.json; status is "complete", or "partial" when a requested component is missing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=os.environ.get("P2P_project_name", ""))
    ap.add_argument("--skill-work", default="skill-work")
    ap.add_argument("--mcp-work", default="mcp-work")
    ap.add_argument("--want-skill", default=os.environ.get("P2P_paper", ""))
    ap.add_argument("--want-mcp", default=os.environ.get("P2P_repo_url", ""))
    a = ap.parse_args()

    out = Path("dist") / f"{a.project}-agent"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    report: dict = {"output": out.as_posix(), "components": {}}

    if a.want_skill:
        pkgs = sorted(p for p in (Path(a.skill_work) / "dist").glob("*-paper") if (p / "SKILL.md").is_file())
        verification = Path(a.skill_work) / "review/verification.json"
        status = json.loads(verification.read_text(encoding="utf-8")).get("status") if verification.is_file() else None
        if len(pkgs) == 1 and status in ("reviewed", "reviewed_with_limitations"):
            dest = out / "skill" / pkgs[0].name
            shutil.copytree(pkgs[0], dest)
            mismatched = [f.relative_to(pkgs[0]).as_posix() for f in pkgs[0].rglob("*") if f.is_file()
                          and sha(f) != sha(dest / f.relative_to(pkgs[0]))]
            report["components"]["skill"] = {"status": "complete" if not mismatched else "failed",
                                             "path": dest.as_posix(), "verification": status,
                                             "mismatched": mismatched}
        else:
            report["components"]["skill"] = {"status": "missing", "found": [p.as_posix() for p in pkgs],
                                             "verification": status}

    if a.want_mcp:
        zips = sorted((Path(a.mcp_work) / "dist").glob("*-mcp.zip"))
        done = (Path(a.mcp_work) / ".pipeline/delivery_done").is_file()
        if len(zips) == 1 and done:
            dest = out / "mcp"
            with zipfile.ZipFile(zips[0]) as z:
                bad = z.testzip()
                z.extractall(dest)
                mismatched = [i.filename for i in z.infolist() if not i.is_dir()
                              and hashlib.sha256(z.read(i)).hexdigest() != sha(dest / i.filename)]
            report["components"]["mcp"] = {"status": "complete" if not (bad or mismatched) else "failed",
                                           "zip": zips[0].as_posix(), "zip_sha256": sha(zips[0]),
                                           "path": dest.as_posix(), "mismatched": mismatched}
        else:
            report["components"]["mcp"] = {"status": "missing", "found": [z.as_posix() for z in zips],
                                           "delivery_done": done}

    if not report["components"]:
        raise SystemExit("nothing requested: set paper=... and/or repo_url=...")
    states = {c["status"] for c in report["components"].values()}
    report["status"] = "complete" if states == {"complete"} else "partial"
    Path("reports").mkdir(exist_ok=True)
    Path("reports/combined.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"combined result: {report['status']} -> {out.as_posix()} "
          + ", ".join(f"{k}={v['status']}" for k, v in report["components"].items()))


if __name__ == "__main__":
    main()
