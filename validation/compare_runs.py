"""Validation: compare one TISSUE analysis computed three ways on the same input.

  A  direct run      validation/tissue_direct_run.py (README Tutorials 1+2 code, no agents)
  B  agent execution paper2mcp's tutorial-executor output (notebooks/readme_upstream/data/)
  C  agent tools     the paper2mcp-built MCP server (src/TISSUE_mcp.py), called through a FastMCP client
                     with the README parameters

Cells are matched by obs name. Compares per-cell predictions, interval bounds and summary metrics,
and writes validation/comparison/{comparison.json, comparison.md, figure_comparison.png}.
Run with the paper2mcp project environment (it has tissue, anndata and fastmcp):

    runs/tissue-run2/TISSUE-env/Scripts/python validation/compare_runs.py \
        --direct validation/direct_run --run runs/tissue-run2 --out validation/comparison
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

TOL = 1e-9  # absolute tolerance for "identical" (floating-point noise only)


def metrics(actual, pred, lo, hi):
    from scipy.stats import pearsonr, spearmanr
    return {"pearson_r": float(pearsonr(actual, pred)[0]), "spearman_rho": float(spearmanr(actual, pred)[0]),
            "mae": float(np.mean(np.abs(actual - pred))),
            "pi_coverage_target_gene": float(np.mean((actual >= lo) & (actual <= hi))),
            "pi_width_median": float(np.median(hi - lo))}


def load_direct(d: Path):
    z = np.load(d / "predictions.npz", allow_pickle=False)
    names = [str(x) for x in z["obs_names"]]
    return names, {k: z[k] for k in ("actual", "pred", "lo", "hi")}


def load_agent_execution(run: Path, gene: str):
    import anndata
    data = run / "notebooks" / "readme_upstream" / "data"
    ad = anndata.read_h5ad(data / "readme_upstream_result.h5ad")
    actual = np.load(data / "target_expn.npy").flatten()
    k = "spage_predicted_expression"
    return list(map(str, ad.obs_names)), {"actual": actual, "pred": ad.obsm[k][gene].values,
                                         "lo": ad.obsm[k + "_lo"][gene].values,
                                         "hi": ad.obsm[k + "_hi"][gene].values}


def load_agent_tools(run: Path, tissue_repo: Path, gene: str, out: Path, seed: int = 444):
    """Call the delivered MCP server's tools exactly as a client would, with the README parameters."""
    import anndata
    sys.path.insert(0, str(run / "src"))
    from fastmcp import Client
    from TISSUE_mcp import mcp

    data = tissue_repo / "tests" / "data"
    work = Path(tempfile.mkdtemp(prefix="tissue_tools_"))  # scratch tool outputs (~11 MB), regenerated each run

    async def go():
        async with Client(mcp) as c:
            p = (await c.call_tool("tissue_predict_gene_expression", {
                "spatial_counts_path": str(data / "Spatial_count.txt"), "spatial_loc_path": str(data / "Locations.txt"),
                "rnaseq_counts_path": str(data / "scRNA_count.txt"), "target_genes": [gene], "method": "spage",
                "n_folds": 10, "n_pv": 10, "random_seed": seed, "output_dir": str(work)})).data
            c2 = (await c.call_tool("tissue_calibrate_prediction_intervals", {
                "adata_path": p["artifacts"][0]["path"], "alpha_level": 0.23, "graph_method": "fixed_radius",
                "n_neighbors": 15, "grouping_method": "kmeans_gene_cell", "k": 4, "k2": 2, "output_dir": str(work)})).data
            return p, c2

    p, c2 = asyncio.run(go())
    ad = anndata.read_h5ad(c2["artifacts"][0]["path"])
    k = "spage_predicted_expression"
    calls = {"predict": {k_: v for k_, v in p.items() if k_ != "reference"},
             "calibrate": {k_: v for k_, v in c2.items() if k_ not in ("reference", "obsm_keys")}}
    # the tool output holds predictions only; the held-out truth is the same input column
    return list(map(str, ad.obs_names)), {"pred": ad.obsm[k][gene].values, "lo": ad.obsm[k + "_lo"][gene].values,
                                         "hi": ad.obsm[k + "_hi"][gene].values}, calls


def align(ref_names, names, arrays):
    pos = {n: i for i, n in enumerate(names)}
    missing = [n for n in ref_names if n not in pos]
    if missing or len(names) != len(ref_names):
        raise SystemExit(f"cell sets differ: {len(missing)} of {len(ref_names)} reference cells missing")
    idx = np.array([pos[n] for n in ref_names])
    return {k: np.asarray(v)[idx] for k, v in arrays.items()}


def diff(a, b):
    d = np.abs(np.asarray(a, float) - np.asarray(b, float))
    return {"max_abs_diff": float(d.max()), "identical_within_tol": bool(d.max() <= TOL)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--direct", required=True)
    ap.add_argument("--run", required=True, help="paper2mcp run folder (e.g. runs/tissue-run2)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--gene", default="plp1")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    run = Path(a.run).resolve()
    tissue_repo = run / "repo" / "TISSUE"

    names, A = load_direct(Path(a.direct))
    bn, B = load_agent_execution(run, a.gene)
    B = align(names, bn, B)
    cn, C, calls = load_agent_tools(run, tissue_repo, a.gene, out)
    C = align(names, cn, C)
    C["actual"] = A["actual"]

    direct_meta = json.loads((Path(a.direct) / "metrics.json").read_text())["run"]
    res = {"gene": a.gene, "n_cells": len(names), "tolerance": TOL, "direct_run": direct_meta,
           "metrics": {"A_direct": metrics(**A), "B_agent_execution": metrics(**B), "C_agent_tools": metrics(**C)},
           "per_cell": {}, "tool_calls": calls}
    res["per_cell"]["A_vs_B"] = {k: diff(A[k], B[k]) for k in ("actual", "pred", "lo", "hi")}
    # C's tool output holds predictions only (its "actual" is A's, so it is not compared)
    res["per_cell"]["A_vs_C"] = {k: diff(A[k], C[k]) for k in ("pred", "lo", "hi")}

    # negative control: the same tools with a different CV seed must NOT match, or the comparison proves nothing
    nn, N, _ = load_agent_tools(run, tissue_repo, a.gene, out, seed=7)
    N = align(names, nn, N)
    N["actual"] = A["actual"]
    res["negative_control"] = {"what": "agent tools with random_seed=7 instead of TISSUE's default 444",
                               "metrics": metrics(**N),
                               "per_cell": {k: diff(A[k], N[k]) for k in ("pred", "lo", "hi")}}
    res["negative_control"]["detected"] = not all(v["identical_within_tol"]
                                                  for v in res["negative_control"]["per_cell"].values())
    keys = res["metrics"]["A_direct"]
    res["metric_max_abs_diff"] = {k: max(abs(res["metrics"][m][k] - keys[k]) for m in res["metrics"]) for k in keys}
    res["all_identical"] = all(v["identical_within_tol"] for c in res["per_cell"].values() for v in c.values())
    (out / "comparison.json").write_text(json.dumps(res, indent=2))

    # markdown table for the report
    rows = ["| Metric | A: direct run | B: agent tutorial execution | C: agent-built MCP tools | max abs diff |",
            "|---|---|---|---|---|"]
    for k in keys:
        rows.append(f"| {k} | " + " | ".join(f"{res['metrics'][m][k]:.6f}" for m in res["metrics"])
                    + f" | {res['metric_max_abs_diff'][k]:.1e} |")
    rows += ["", "| Per-cell comparison | max abs diff | identical (tol 1e-9) |", "|---|---|---|"]
    for label, c in res["per_cell"].items():
        for k, v in c.items():
            rows.append(f"| {label} {k} | {v['max_abs_diff']:.1e} | {v['identical_within_tol']} |")
    nc = res["negative_control"]
    rows += ["", f"Negative control ({nc['what']}): differences detected = {nc['detected']}; "
             + ", ".join(f"{k} max abs diff {v['max_abs_diff']:.3g}" for k, v in nc["per_cell"].items())
             + f"; Pearson r {nc['metrics']['pearson_r']:.6f}, PI coverage {nc['metrics']['pi_coverage_target_gene']:.6f}."]
    (out / "comparison.md").write_text("\n".join(rows) + "\n")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(13, 4))
    for axis, (lab, X), col in zip(ax[:2], (("B: agent execution", B), ("C: agent tools", C)), ("tab:orange", "tab:green")):
        axis.scatter(A["pred"], X["pred"], s=3, c=col, rasterized=True)
        lim = [min(A["pred"].min(), X["pred"].min()), max(A["pred"].max(), X["pred"].max())]
        axis.plot(lim, lim, "k--", lw=0.8)
        axis.set_xlabel("A: direct run, predicted plp1"); axis.set_ylabel(f"{lab}, predicted plp1")
        axis.set_title(f"{lab}\nmax |diff| = {np.abs(A['pred'] - X['pred']).max():.1e}")
    m = ["pearson_r", "pi_coverage_target_gene"]
    x = np.arange(len(m)); w = 0.27
    for i, (lab, col) in enumerate((("A_direct", "tab:blue"), ("B_agent_execution", "tab:orange"),
                                    ("C_agent_tools", "tab:green"))):
        ax[2].bar(x + (i - 1) * w, [res["metrics"][lab][k] for k in m], w, label=lab, color=col)
    ax[2].axhline(0.77, color="k", ls=":", lw=1, label="nominal coverage 0.77")
    ax[2].set_xticks(x); ax[2].set_xticklabels(["Pearson r", "PI coverage"]); ax[2].legend(fontsize=7)
    ax[2].set_title("Summary metrics, plp1 held out")
    fig.tight_layout(); fig.savefig(out / "figure_comparison.png", dpi=150)

    print((out / "comparison.md").read_text())
    ok = res["all_identical"] and nc["detected"]
    print("VALIDATION PASSED: A, B and C identical; negative control detected" if ok else "VALIDATION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
