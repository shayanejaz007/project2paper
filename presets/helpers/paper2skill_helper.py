"""Deterministic coordinator steps for the Paper2Skill workflow.

  prepare  fetch/copy inputs into sources/ and run upstream `paper_bundle.py prepare`
  assign   split every document's pages into exclusive reviewer assignments
  check    confirm an assignment's pages are marked reviewed with notes

Inputs and names come from P2P_* environment variables set by project2paper (no shell quoting).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path


def _inputs(raw: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"[,\n]", raw) if p.strip()]
    if not parts:
        raise SystemExit("no paper inputs given (set --set paper=<pdf/url>[,<supplement>,...])")
    return parts


def cmd_prepare(a) -> None:
    src = Path("sources")
    src.mkdir(exist_ok=True)
    fetched = []
    for item in _inputs(a.inputs):
        if re.match(r"https?://", item):
            name = re.sub(r"[^A-Za-z0-9._-]+", "_", item.rstrip("/").split("/")[-1].split("?")[0]) or "paper.pdf"
            if not Path(name).suffix:
                name += ".pdf"
            dest = src / name
            if not dest.exists():
                print(f"downloading {item}")
                req = urllib.request.Request(item, headers={"User-Agent": "project2paper-paper2skill"})
                with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                    shutil.copyfileobj(r, f)
        else:
            p = Path(os.path.expanduser(item))
            if not p.is_absolute() and a.input_base:
                p = Path(a.input_base) / p
            if not p.exists():
                raise SystemExit(f"input not found: {p}")
            dest = src / p.name
            if p.is_dir():
                shutil.copytree(p, dest, dirs_exist_ok=True)
            elif not dest.exists():
                shutil.copy2(p, dest)
        fetched.append(dest)
    if Path(a.work).exists():
        print(f"{a.work} already prepared; leaving it unchanged")
        return
    cmd = ["uv", "run", "-q", a.bundle_script, "prepare", *map(str, fetched), "--work", a.work, "--name", a.name]
    if a.title:
        cmd += ["--title", a.title]
    if a.main:
        main = Path(a.main).name if not re.match(r"https?://", a.main) else None
        matches = [f for f in fetched if main and f.name == main] or \
                  [f for f in fetched if re.match(r"https?://", a.main) and a.main.rstrip("/").endswith(f.stem)]
        if not matches:
            raise SystemExit(f"--main {a.main} is not among the inputs")
        cmd += ["--main", str(matches[0])]
    print("$", " ".join(cmd))
    sys.exit(subprocess.run(cmd).returncode)


def cmd_assign(a) -> None:
    work = Path(a.work)
    items = []
    for doc in sorted((work / "documents").iterdir()):
        pages = sorted((doc / "pages").glob("page-*.json"))
        for i in range(0, len(pages), a.pages):
            chunk = pages[i:i + a.pages]
            first, last = (int(p.stem.split("-")[1]) for p in (chunk[0], chunk[-1]))
            ident = re.sub(r"[^a-z0-9]+", "_", f"{doc.name}_p{first:04d}_{last:04d}".lower()).strip("_")
            items.append({"id": ident, "document": doc.name, "first_page": first, "last_page": last,
                          "pages": [p.as_posix() for p in chunk],
                          "previews": [p.as_posix().replace("/pages/", "/previews/").replace(".json", ".png")
                                       for p in chunk],
                          "owns": [p.as_posix() for p in chunk]})
    if not items:
        raise SystemExit("no document pages found; run extract first")
    Path(a.out).write_text(json.dumps({"assignments": items}, indent=2), encoding="utf-8")
    print(f"{len(items)} review assignments over {sum(len(i['pages']) for i in items)} pages -> {a.out}")


def cmd_check(a) -> None:
    data = json.loads(Path(a.assignments).read_text(encoding="utf-8"))
    item = next((i for i in data["assignments"] if i["id"] == a.id), None)
    if item is None:
        raise SystemExit(f"unknown assignment {a.id}")
    bad = []
    for p in item["pages"]:
        page = json.loads(Path(p).read_text(encoding="utf-8"))
        if page.get("reviewed") is not True:
            bad.append(f"{p}: reviewed is not true")
        elif not str(page.get("review_notes", "")).strip():
            bad.append(f"{p}: review_notes is empty")
    if bad:
        raise SystemExit("\n".join(bad))
    print(f"{a.id}: {len(item['pages'])} pages reviewed")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--inputs", default=os.environ.get("P2P_paper", ""))
    p.add_argument("--input-base", default=os.environ.get("P2P_input_base", ""))
    p.add_argument("--name", default=os.environ.get("P2P_skill_name", ""))
    p.add_argument("--title", default=os.environ.get("P2P_title", ""))
    p.add_argument("--main", default=os.environ.get("P2P_main", ""))
    p.add_argument("--work", default="review")
    p.add_argument("--bundle-script", required=True)
    p.set_defaults(func=cmd_prepare)
    p = sub.add_parser("assign")
    p.add_argument("--work", default="review")
    p.add_argument("--pages", type=int, default=int(os.environ.get("P2P_pages_per_reviewer", "8")))
    p.add_argument("--out", default="review/assignments.json")
    p.set_defaults(func=cmd_assign)
    p = sub.add_parser("check")
    p.add_argument("--assignments", default="review/assignments.json")
    p.add_argument("--id", default=os.environ.get("P2P_key", ""))
    p.set_defaults(func=cmd_check)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
