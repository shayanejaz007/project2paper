"""Build the course-project submission ZIP: source, tests, validation, report and the agent run logs.

    python make_submission.py            # writes dist/project2paper-tissue-submission.zip

Left out on purpose: virtual environments (rebuilt from the requirements files), the cloned TISSUE
repositories (re-cloned at the pinned commit, see REPRODUCE.md), the verifier's regenerated test outputs
(tests/results, 1.7 GB), scratch folders, caches and .env.
Before writing, every included text file is scanned for credentials; the build stops if one is found.
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dist" / "project2paper-tissue-submission.zip"
TOP = "project2paper-tissue"

FILES = ["README.md", "REPRODUCE.md", "PROJECT_SUMMARY.md", "CHANGES.md", "pyproject.toml", "uv.lock",
         "setup.sh", "setup.ps1", "p2p.ps1", ".env.example", ".gitignore", ".gitattributes", "make_submission.py",
         "collect_papers.py"]
# submission/ holds every generated paper as PDF (refreshed by collect_papers.py)
DIRS = ["project2paper", "presets", "workflows", "tests", "examples", "validation", "report", "submission"]
# agent runs: what each one recorded (ledger, reports, logs, stage markers, delivered outputs)
RUNS = {
    "runs/tissue-run2": [".pipeline", ".project2paper", "reports", "dist", "src", "tests", "notebooks",
                         "USAGE.md", "pytest.ini"],
    "runs/tissue": [".pipeline", ".project2paper", "reports", "dist", "USAGE.md"],  # run 1, kept as failure evidence
    "runs/tissue-report": [".pipeline", ".project2paper", "brief", "literature", "experiments", "paper",
                           "review", "reports", "p2p"],
    # its dist/ ZIP is left out: it is the uncorrected draft (67% label, no figures); report/ holds the final report
    "runs/tissue-report-v2": [".pipeline", ".project2paper", "brief", "literature", "experiments", "paper",
                              "review", "reports", "p2p"],  # same inputs, rewritten role prompts
    # split federated learning paper: 11 experiments on the GPU (CIFAR-10 itself is re-downloaded by torchvision;
    # the cloned repository is left out, its URL is in the ledger)
    "runs/sfl-paper": [".pipeline", ".project2paper", "brief", "literature", "experiments", "paper", "review",
                       "reports", "dist", "p2p"],
    "runs/computeid": [".pipeline", ".project2paper", "brief", "literature", "experiments", "paper", "review",
                       "reports", "p2p"],  # first test run of project2paper
}
RUN_SCRIPTS = ["runs/start-tissue-report.ps1", "runs/tissue-report-notes.txt", "runs/start-tissue-report-v2.ps1",
               "runs/start-sfl-paper.ps1", "runs/sfl-paper-notes.txt"]
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".venv", "tmp", ".git", "node_modules"}
SKIP_SUFFIX = {".pyc", ".aux", ".log.bak", ".synctex.gz"}
MAX_FILE = 25 * 1024 * 1024

SECRET = re.compile(r"(sk-ant-[A-Za-z0-9_-]{20,}|sk-or-v1-[A-Za-z0-9]{20,}|sk-proj-[A-Za-z0-9_-]{20,}|"
                    r"\bsk-[A-Za-z0-9]{32,}|AIza[0-9A-Za-z_-]{35}|gh[pousr]_[A-Za-z0-9]{36}|"
                    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)")


# regenerated each time the verifier's tests run (1.7 GB of .h5ad files); the test code and logs are kept
SKIP_PREFIX = ("runs/tissue-run2/tests/results/", "runs/tissue/tests/results/",
               "runs/sfl-paper/experiments/data/")  # CIFAR-10; torchvision downloads it again when needed


def wanted(p: Path) -> bool:
    rel = p.relative_to(ROOT)
    return (not rel.as_posix().startswith(SKIP_PREFIX) and p.is_file() and not (set(rel.parts) & SKIP_PARTS) and p.suffix not in SKIP_SUFFIX
            and not any(part.endswith("-env") for part in rel.parts) and p.name != ".env")


def collect() -> list[Path]:
    out = [ROOT / f for f in FILES + RUN_SCRIPTS]
    for d in DIRS:
        out += sorted(p for p in (ROOT / d).rglob("*") if wanted(p))
    for run, parts in RUNS.items():
        for part in parts:
            q = ROOT / run / part
            out += [q] if q.is_file() else sorted(p for p in q.rglob("*") if wanted(p))
    missing = [str(p.relative_to(ROOT)) for p in out if not p.is_file()]
    if missing:
        raise SystemExit(f"missing files: {missing}")
    return out


def env_values() -> list[str]:
    env = ROOT / ".env"
    if not env.is_file():
        return []
    vals = []
    for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            v = line.split("=", 1)[1].strip().strip("'\"")
            if len(v) >= 12:
                vals.append(v)
    return vals


def main() -> int:
    files = collect()
    big = [p for p in files if p.stat().st_size > MAX_FILE]
    if big:
        raise SystemExit(f"files over {MAX_FILE >> 20} MB: {[str(p.relative_to(ROOT)) for p in big]}")
    secrets, own = [], env_values()
    for p in files:
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, ValueError):
            continue
        if SECRET.search(text) or any(v in text for v in own):
            secrets.append(str(p.relative_to(ROOT)))
    if secrets:
        print("credential-like strings found, not packaging:", *secrets, sep="\n  ")
        return 1
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, f"{TOP}/{p.relative_to(ROOT).as_posix()}")
    print(f"{len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.1f} MB uncompressed, "
          f"no credentials found -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
