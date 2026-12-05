"""Direct (no-agent) run of TISSUE README Tutorials 1+2: the validation baseline.

Runs the tutorial code as published (SpaGE prediction of held-out gene plp1, TISSUE calibration,
77% prediction intervals, alpha 0.23) on the bundled tests/data, with fixed seeds, and writes metrics + a figure.

    python validation/tissue_direct_run.py --tissue-repo PATH/TO/TISSUE --out validation/direct_run [--seed 0]
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tissue-repo", required=True, help="checkout of https://github.com/sunericd/TISSUE")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--target-gene", default="plp1")
    a = ap.parse_args()

    repo = Path(a.tissue_repo).resolve()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(repo))
    os.chdir(repo)  # tutorial paths are relative to the repo root

    import warnings
    warnings.filterwarnings("ignore")
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.stats import pearsonr, spearmanr
    import tissue.main

    random.seed(a.seed)
    np.random.seed(a.seed)

    # ---- Tutorial 1: load, preprocess, hold out target gene, SpaGE prediction (README parameters)
    adata, rna = tissue.main.load_paired_datasets("tests/data/Spatial_count.txt",
                                                  "tests/data/Locations.txt",
                                                  "tests/data/scRNA_count.txt")
    adata.var_names = [x.lower() for x in adata.var_names]
    rna.var_names = [x.lower() for x in rna.var_names]
    tissue.main.preprocess_data(rna, standardize=False, normalize=True)
    genes = np.intersect1d(adata.var_names, rna.var_names)
    adata = adata[:, genes].copy()
    tg = a.target_gene
    actual = np.asarray(adata[:, tg].X).flatten().copy()
    adata = adata[:, [g for g in genes if g != tg]].copy()
    tissue.main.predict_gene_expression(adata, rna, [tg], method="spage", n_folds=10, n_pv=10)

    # ---- Tutorial 2: spatial graph, calibration, 77% prediction intervals (alpha 0.23 as in README; the CI spans 1-alpha.
    # Note: the README comment above that call says "67% coverage", which is the default alpha 0.33, not 0.23)
    tissue.main.build_spatial_graph(adata, method="fixed_radius", n_neighbors=15)
    tissue.main.conformalize_spatial_uncertainty(adata, "spage_predicted_expression", calib_genes=adata.var_names,
                                                 grouping_method="kmeans_gene_cell", k=4, k2=2)
    tissue.main.conformalize_prediction_interval(adata, "spage_predicted_expression", calib_genes=adata.var_names,
                                                 alpha_level=0.23)

    pred = adata.obsm["spage_predicted_expression"][tg].values
    lo = adata.obsm["spage_predicted_expression_lo"][tg].values
    hi = adata.obsm["spage_predicted_expression_hi"][tg].values
    inside = (actual >= lo) & (actual <= hi)

    # coverage over the calibration genes (their cross-validated predictions vs measured values)
    cal = [g for g in adata.var_names if g in adata.obsm["spage_predicted_expression_lo"].columns]
    X = np.asarray(adata[:, cal].X)
    L = adata.obsm["spage_predicted_expression_lo"][cal].values
    H = adata.obsm["spage_predicted_expression_hi"][cal].values
    cal_cov = float(((X >= L) & (X <= H)).mean())

    metrics = {
        "target_gene": tg,
        "n_cells": int(adata.shape[0]),
        "n_shared_genes": int(len(genes)),
        "n_rna_cells": int(rna.shape[0]),
        "pearson_r": float(pearsonr(actual, pred)[0]),
        "spearman_rho": float(spearmanr(actual, pred)[0]),
        "mae": float(np.mean(np.abs(actual - pred))),
        "target_alpha": 0.23,
        "target_coverage": 0.77,
        "pi_coverage_target_gene": float(inside.mean()),
        "pi_coverage_calibration_genes": cal_cov,
        "pi_width_median": float(np.median(hi - lo)),
    }
    try:
        commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                                text=True).stdout.strip()
    except OSError:
        commit = ""
    import scanpy, squidpy  # noqa: E401
    run_info = {"seed": a.seed, "tissue_commit": commit, "python": platform.python_version(),
                "platform": platform.platform(), "numpy": np.__version__, "scanpy": scanpy.__version__,
                "squidpy": squidpy.__version__, "parameters": {"method": "spage", "n_folds": 10, "n_pv": 10,
                "graph": "fixed_radius/15", "grouping": "kmeans_gene_cell k=4 k2=2", "alpha_level": 0.23}}
    (out / "metrics.json").write_text(json.dumps({"metrics": metrics, "run": run_info}, indent=2))
    np.savez(out / "predictions.npz", actual=actual, pred=pred, lo=lo, hi=hi,
             spatial=np.asarray(adata.obsm["spatial"]), obs_names=np.asarray(adata.obs_names, dtype=str))

    # ---- figure: actual vs predicted, and |error| vs PI width (as in the README plots)
    xy = np.asarray(adata.obsm["spatial"])

    def clip(v):
        v = np.log1p(np.clip(v, 0, None))
        return np.minimum(v, np.percentile(v, 95))

    fig, ax = plt.subplots(1, 4, figsize=(16, 4))
    for axis, vals, title in zip(ax, [actual, pred, np.abs(actual - pred), hi - lo],
                                 ["Actual " + tg, "SpaGE predicted", "|error|", "TISSUE 77% PI width (alpha 0.23)"]):
        im = axis.scatter(xy[:, 0], xy[:, 1], s=2, c=clip(vals), rasterized=True)
        axis.set_title(title); axis.axis("off"); fig.colorbar(im, ax=axis, fraction=0.046)
    fig.suptitle(f"TISSUE direct run (seed {a.seed}): r={metrics['pearson_r']:.3f}, "
                 f"PI coverage={metrics['pi_coverage_target_gene']:.3f}")
    fig.tight_layout()
    fig.savefig(out / "figure_direct_run.png", dpi=150)
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
