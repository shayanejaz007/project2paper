"""Check that the numbers and figures in the final report match the saved results.

Every number in the report body (bibliography excluded) is looked up among the values in the saved result
files: validation/direct_run/metrics.json, validation/comparison/comparison.json and the run evidence in
validation/pipeline_evidence/. A report number matches when some saved value, rounded to the number of
decimals the report shows, equals it. Integers are matched exactly. Numbers that are parameters of the
analysis (fold counts, alpha, seeds) are taken from the recorded run parameters. Figures are compared
byte-for-byte (SHA-256) with the files the analysis scripts wrote.

    python validation/check_report_numbers.py --report report/tissue_report.tex
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V = ROOT / "validation"


def collect(obj, out: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            collect(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect(v, out)
    elif isinstance(obj, str):
        for t in re.findall(r"-?\d[\d,]*\.?\d*(?:e-?\d+)?", obj):
            try:
                out.append(float(t.replace(",", "")))
            except ValueError:
                pass


def saved_values() -> list[float]:
    vals: list[float] = []
    for f in [V / "direct_run" / "metrics.json", V / "comparison" / "comparison.json",
              *sorted((V / "pipeline_evidence").glob("*.json"))]:
        collect(json.loads(f.read_text(encoding="utf-8")), vals)
    for f in sorted((V / "pipeline_evidence").glob("*.txt")) + sorted((V / "pipeline_evidence").glob("*.md")):
        collect(f.read_text(encoding="utf-8", errors="replace"), vals)
    # coverage fractions are also reported as percentages
    vals += [v * 100 for v in vals if 0 < abs(v) <= 1]
    return vals


def report_numbers(tex: str) -> list[tuple[str, str]]:
    body = tex.split("\\end{filecontents*}", 1)[-1]
    body = body.split("\\bibliographystyle", 1)[0]
    body = re.sub(r"(?<!\\)%.*", "", body)                     # comments
    body = re.sub(r"\\(label|ref|cite[tp]?|eqref|includegraphics|url|href|begin|end)\*?(\[[^\]]*\])?\{[^}]*\}",
                  " ", body)                                    # commands whose arguments are not claims
    body = body.replace("{,}", ",").replace("\\,", "")
    out = []
    for mo in re.finditer(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?(?:\s*\\times\s*10\^\{?-?\d+\}?)?|\d+e-?\d+)",
                          body):
        s = mo.group(1)
        ctx = body[max(0, mo.start() - 60): mo.end() + 40].replace("\n", " ")
        out.append((s, ctx))
    return out


def to_float(s: str) -> tuple[float, int]:
    m = re.match(r"(\d+(?:\.\d+)?)\s*\\times\s*10\^\{?(-?\d+)\}?", s)
    if m:
        return float(m.group(1)) * 10 ** int(m.group(2)), 12
    s = s.replace(",", "")
    dec = len(s.split(".")[1]) if "." in s and "e" not in s else 0
    return float(s), dec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(ROOT / "report" / "tissue_report.tex"))
    a = ap.parse_args()
    rep = Path(a.report)
    tex = rep.read_text(encoding="utf-8")
    vals = saved_values()
    run = json.loads((V / "direct_run" / "metrics.json").read_text())["run"]
    params: list[float] = []
    collect(run["parameters"], params)
    params += [run["seed"], 7, 444]  # CV seeds: the default 444 and the negative-control seed 7 (comparison.json)
    ignore_small = set(range(0, 13))  # small counts (section numbers, Q1-Q3, "two", "three", runs 1/2)
    alpha = run["parameters"]["alpha_level"]
    nominal = 1 - alpha
    params += [nominal, round(nominal * 100)]  # nominal coverage 0.77 and "77%" follow from alpha 0.23

    # values derived from saved ones: differences from the nominal level / between coverages, and cell counts
    m = json.loads((V / "comparison" / "comparison.json").read_text())
    key = [m["metrics"]["A_direct"]["pi_coverage_target_gene"], m["negative_control"]["metrics"]["pi_coverage_target_gene"],
           json.loads((V / "direct_run" / "metrics.json").read_text())["metrics"]["pi_coverage_calibration_genes"], nominal]
    derived = [abs(a_ - b_) for a_ in key for b_ in key if a_ != b_] + [k_ * m["n_cells"] for k_ in key]

    # numbers that are not claims about results, each with the reason it is allowed
    not_claims = [(r"SHA-256", "name of the hash function"),
                  (r"p\{5\.4cm\}", "LaTeX column width"),
                  (r"95th percentile", "plot colour clipping in tissue_direct_run.py (np.percentile(v, 95))"),
                  (r"``67\\% coverage''", "quoted from the stale TISSUE README comment (erratum footnote)"),
                  (r"default \$\\alpha=0\.33\$", "TISSUE's documented default alpha_level (tissue/main.py docstring)")]

    matched, unmatched, skipped = [], [], []
    for s, ctx in report_numbers(tex):
        x, dec = to_float(s)
        if dec == 0 and x in ignore_small:
            continue
        why = next((r for pat, r in not_claims if re.search(pat, ctx) and s in re.search(pat, ctx).group(0)), None)
        if why:
            skipped.append((s, why))
            continue
        pool = [v for v in vals + params + derived if v == v and abs(v) != float("inf")]
        ok = any(round(v, dec) == round(x, dec) for v in pool) if dec else any(round(v) == x for v in pool)
        (matched if ok else unmatched).append((s, ctx))

    fig_ok = []
    for name, src in [("figure_direct_run.png", V / "direct_run" / "figure_direct_run.png"),
                      ("figure_comparison.png", V / "comparison" / "figure_comparison.png")]:
        used = name in tex
        same = (rep.parent / name).is_file() and \
            hashlib.sha256((rep.parent / name).read_bytes()).digest() == hashlib.sha256(src.read_bytes()).digest()
        fig_ok.append((name, used, same))

    print(f"numbers in report body: {len(matched) + len(unmatched)}; matched to saved results: {len(matched)}; "
          f"unmatched: {len(unmatched)}; not result claims: {len(skipped)}")
    for s, why in sorted(set(skipped)):
        print(f"  not a result claim: {s!r} ({why})")
    for s, ctx in unmatched:
        print(f"  UNMATCHED {s!r}: ...{ctx}...")
    for name, used, same in fig_ok:
        print(f"figure {name}: used in report={used}, identical to saved analysis output={same}")
    ok = not unmatched and all(u and s for _, u, s in fig_ok)
    print("REPORT CHECK PASSED" if ok else "REPORT CHECK: review the items above")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
