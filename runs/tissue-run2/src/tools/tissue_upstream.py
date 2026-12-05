"""Tools extracted from TISSUE/README.md (Tutorials 1-2) using the public tissue.main API."""
import tempfile
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from fastmcp import FastMCP

REFERENCE = "https://github.com/sunericd/TISSUE/blob/2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf/README.md"
tissue_upstream_mcp = FastMCP(name="tissue_upstream")


def _fresh_dir(output_dir, prefix):
    base = Path(output_dir).resolve() if output_dir else Path(tempfile.gettempdir())
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(base)))


@tissue_upstream_mcp.tool()
def tissue_predict_gene_expression(
    spatial_counts_path: Annotated[str, "Spatial counts text file (rows are cells, columns genes; Li et al. 2022 format)"],
    spatial_loc_path: Annotated[str, "Spatial cell locations text file (rows are cells)"],
    rnaseq_counts_path: Annotated[str, "scRNAseq counts text file (rows are genes, columns cells)"],
    target_genes: Annotated[list[str], "Genes to predict; must be present in the scRNAseq data (they are held out of the spatial data)"],
    method: Annotated[Literal["spage", "knn", "tangram"], "Baseline imputation method"] = "spage",
    n_folds: Annotated[int, "Cross-validation folds over the remaining spatial genes used for confidence/calibration"] = 10,
    n_pv: Annotated[int, "Number of principal vectors for SpaGE (method='spage' only)"] = 10,
    knn_n_neighbors: Annotated[int, "Neighbors in Harmony space for the kNN imputation (method='knn' only)"] = 50,
    lowercase_gene_names: Annotated[bool, "Lowercase gene names in both datasets so they match (as in the README)"] = True,
    normalize_rnaseq: Annotated[bool, "Normalize and log-transform scRNAseq data before imputation (as in the README)"] = True,
    random_seed: Annotated[int, "Seed used to choose CV folds"] = 444,
    output_dir: Annotated[str, "Base output directory; a fresh subdirectory is created (empty string uses the system temp directory)"] = "",
) -> dict:
    """Predict held-out gene expression in spatial data from paired scRNAseq with TISSUE's baseline imputation and CV.
    Input is spatial counts/locations and scRNAseq count files plus target genes; output is an h5ad with obsm['<method>_predicted_expression'].
    """
    import tissue.main

    adata, rna = tissue.main.load_paired_datasets(spatial_counts_path, spatial_loc_path, rnaseq_counts_path)
    if lowercase_gene_names:
        adata.var_names = [x.lower() for x in adata.var_names]
        rna.var_names = [x.lower() for x in rna.var_names]
        targets = [g.lower() for g in target_genes]
    else:
        targets = list(target_genes)
    missing = [g for g in targets if g not in rna.var_names]
    if missing:
        raise ValueError(f"Target genes not in scRNAseq data: {missing}")
    if normalize_rnaseq:
        tissue.main.preprocess_data(rna, standardize=False, normalize=True)
    shared = np.intersect1d(adata.var_names, rna.var_names)
    adata = adata[:, shared].copy()
    adata = adata[:, [g for g in shared if g not in targets]].copy()
    kwargs = {"n_pv": n_pv} if method == "spage" else ({"n_neighbors": knn_n_neighbors} if method == "knn" else {})
    tissue.main.predict_gene_expression(adata, rna, targets, method=method, n_folds=n_folds,
                                        random_seed=random_seed, **kwargs)
    key = f"{method}_predicted_expression"
    out = _fresh_dir(output_dir, "tissue_predict_") / "predicted.h5ad"
    adata.write_h5ad(out)
    return {"message": f"Predicted {len(targets)} gene(s) with {method} for {adata.n_obs} cells",
            "reference": REFERENCE,
            "artifacts": [{"description": "AnnData with predictions in obsm", "path": str(out.resolve())}],
            "predicted_obsm_key": key, "n_cells": int(adata.n_obs), "n_calibration_genes": int(adata.n_vars),
            "target_genes": targets}


@tissue_upstream_mcp.tool()
def tissue_calibrate_prediction_intervals(
    adata_path: Annotated[str, "h5ad from tissue_predict_gene_expression (needs obsm['spatial'] and the predicted obsm key)"],
    predicted_key: Annotated[str, "obsm key of predicted expression, e.g. 'spage_predicted_expression'"] = "spage_predicted_expression",
    alpha_level: Annotated[float, "Miscoverage level; intervals have 1-alpha nominal coverage"] = 0.23,
    graph_method: Annotated[Literal["fixed_radius", "fixed", "delaunay", "delaunay_radius", "radius"], "Spatial graph construction method"] = "fixed_radius",
    n_neighbors: Annotated[int, "Neighbors for the spatial graph (used by fixed_radius/knn as in the source)"] = 15,
    grouping_method: Annotated[Literal["kmeans_gene_cell", "none"], "Stratified grouping of genes/cells for calibration"] = "kmeans_gene_cell",
    k: Annotated[int, "Number of gene clusters for grouping"] = 4,
    k2: Annotated[int, "Number of cell clusters for grouping"] = 2,
    compute_wasserstein: Annotated[bool, "Also compute Wasserstein distance between score distributions"] = False,
    output_dir: Annotated[str, "Base output directory; a fresh subdirectory is created (empty string uses the system temp directory)"] = "",
) -> dict:
    """Build a spatial graph and compute TISSUE cell-centric uncertainty and conformal prediction intervals.
    Input is a prediction h5ad; output is a calibrated h5ad with _lo/_hi obsm intervals and a CSV of mean interval widths per gene.
    """
    import anndata
    import tissue.main

    adata = anndata.read_h5ad(adata_path)
    if predicted_key not in adata.obsm:
        raise ValueError(f"obsm key '{predicted_key}' not found; available: {list(adata.obsm.keys())}")
    calib = adata.var_names
    tissue.main.build_spatial_graph(adata, method=graph_method, n_neighbors=n_neighbors)
    tissue.main.conformalize_spatial_uncertainty(adata, predicted_key, calib_genes=calib,
                                                 grouping_method=None if grouping_method == "none" else grouping_method, k=k, k2=k2)
    tissue.main.conformalize_prediction_interval(adata, predicted_key, calib_genes=calib,
                                                 alpha_level=alpha_level, compute_wasserstein=compute_wasserstein)
    outdir = _fresh_dir(output_dir, "tissue_calibrate_")
    h5 = outdir / "calibrated.h5ad"
    adata.write_h5ad(h5)
    lo, hi = adata.obsm[predicted_key + "_lo"], adata.obsm[predicted_key + "_hi"]
    widths = (hi.values - lo.values)
    import pandas as pd
    csv = outdir / "interval_widths.csv"
    pd.DataFrame({"gene": list(hi.columns), "mean_interval_width": widths.mean(axis=0)}).to_csv(csv, index=False)
    return {"message": f"Calibrated intervals (alpha={alpha_level}) for {widths.shape[1]} gene(s)",
            "reference": REFERENCE,
            "artifacts": [{"description": "calibrated AnnData with _lo/_hi intervals", "path": str(h5.resolve())},
                          {"description": "mean interval width per gene", "path": str(csv.resolve())}],
            "obsm_keys": list(adata.obsm.keys()), "mean_interval_width": float(widths.mean())}
