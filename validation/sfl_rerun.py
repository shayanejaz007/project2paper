"""Re-run the agents' split federated learning training for a few rounds and compare with their saved log.

    .venv\\Scripts\\python validation\\sfl_rerun.py            # FedAvg, IID split, seed 1234, 2 rounds
    .venv\\Scripts\\python validation\\sfl_rerun.py --algo v2 --rounds 3

It runs the harness the experiment runners wrote (runs/sfl-paper/experiments/runs/main_iid_seed1234/) with the
same settings as their run, writes its output to a temporary folder (the run folder is not touched), and prints
the per-round test accuracy next to the saved log. Needs CUDA PyTorch. CIFAR-10 is read from
runs/sfl-paper/experiments/data, and torchvision downloads it there (about 170 MB) the first time.

The training code seeds Python, NumPy and PyTorch but does not force deterministic GPU kernels, so a GPU
re-run is close to the saved values but not identical.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent / "runs" / "sfl-paper"
EXP = "experiments/runs/main_iid_seed1234"
ROUND = re.compile(r"\[(\w+)\] round (\d+)/\d+ shard_mean=[\d.]+ global=([\d.]+)")


def rounds(text: str, algo: str) -> dict[int, float]:
    return {int(r): float(acc) for a, r, acc in ROUND.findall(text) if a == algo}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--algo", default="fl", choices=["fl", "sl", "v1", "v2"])
    ap.add_argument("--rounds", type=int, default=2)
    a = ap.parse_args()

    saved_log = RUN / EXP / f"log_{a.algo}.txt"
    saved = rounds(saved_log.read_text(encoding="utf-8"), a.algo)
    print(f"Saved run:  {saved_log.relative_to(RUN.parent.parent)}  (IID split, seed 1234, 1 local epoch)")
    print(f"Re-running {a.algo} for {a.rounds} round(s) with the same settings...\n", flush=True)

    with tempfile.TemporaryDirectory() as out:
        cmd = [sys.executable, f"{EXP}/sfl_harness.py", "--algos", a.algo, "--split", "iid", "--seed", "1234",
               "--rounds", str(a.rounds), "--local_epochs", "1", "--data", "experiments/data", "--out", out]
        proc = subprocess.run(cmd, cwd=RUN, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        print(proc.stdout[-2000:], proc.stderr[-2000:], sep="\n")
        return proc.returncode
    device = next((l for l in proc.stdout.splitlines() if l.startswith("device")), "")
    print(device)
    rerun = rounds(proc.stdout, a.algo)

    print(f"\n{'round':>5}  {'saved log':>10}  {'re-run':>8}  {'difference':>10}")
    for r in sorted(rerun):
        s = saved.get(r)
        diff = f"{rerun[r] - s:+.2f}" if s is not None else "-"
        print(f"{r:>5}  {s if s is not None else '-':>10}  {rerun[r]:>8.2f}  {diff:>10}")
    print("\nTest accuracy in %. Small differences are expected: the GPU kernels are not deterministic.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
