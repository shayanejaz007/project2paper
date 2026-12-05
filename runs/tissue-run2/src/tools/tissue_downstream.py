"""Tools extracted from TISSUE/test.py (README Tutorials 3-6) using tissue.downstream."""
import tempfile
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from fastmcp import FastMCP
from pydantic import Field

REFERENCE = "https://github.com/sunericd/TISSUE/blob/2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf/test.py"
tissue_downstream_mcp = FastMCP(name="tissue_downstream")


def _new_dir(output_dir, prefix):
    base = Path(output_dir).resolve() if output_dir else None
    if base is not None:
        base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=base)).resolve()


def _read(path):
    import anndata as ad
    return ad.read_h5ad(path)


def _check_obsm(adata, imp_method):
    pred = f"{imp_method}_predicted_expression"
    for k in (pred, pred + "_lo", pred + "_hi"):
        if k not in adata.obsm:
            raise ValueError(f"adata.obsm['{k}'] missing; run prediction and interval calibration first")
    return pred


def _proportion(proportion):
    return "otsu" if proportion == "otsu" else float(proportion)


def _strat(adata, col):
    if col is None:
        return None
    if col not in adata.obs:
        raise ValueError(f"stratification column '{col}' not in adata.obs")
    return adata.obs[col].values


@tissue_downstream_mcp.tool()
def tissue_test_multiple_imputation(
    adata_path: Annotated[str, "h5ad produced after TISSUE prediction interval calibration (obsm predicted/_lo/_hi and uns scores)"],
    condition: Annotated[str, "Column in adata.obs defining the comparison groups"],
    group1: Annotated[str, "Value in the condition column for the first group"],
    group2: Annotated[str, "Value in the condition column for the second group"],
    imp_method: Annotated[str, "Imputation method prefix of the obsm key, e.g. 'spage', 'knn', 'tangram'"] = "spage",
    n_imputations: Annotated[int, "Number of multiple imputations"] = 100,
    test: Annotated[Literal["ttest", "wilcoxon_greater", "wilcoxon_less"], "Hypothesis test using multiple imputation"] = "ttest",
    symmetric: Annotated[bool, "Use symmetric prediction-interval scores"] = False,
    seed: Annotated[int, "Random seed for numpy"] = 0,
    output_dir: str | None = Field(None, description="Base output directory; a fresh subdirectory is created"),
) -> dict:
    """Test per-gene differences between two groups with TISSUE multiple imputation.
    Input is a calibrated h5ad and condition groups; output is a per-gene statistics CSV and updated h5ad.
    """
    from tissue.downstream import multiple_imputation_testing

    adata = _read(adata_path)
    pred = _check_obsm(adata, imp_method)
    if condition not in adata.obs:
        raise ValueError(f"condition '{condition}' not in adata.obs")
    obs_vals = adata.obs[condition]
    g1, g2 = group1, group2
    if pd.api.types.is_numeric_dtype(obs_vals.dtype):
        g1, g2 = type(obs_vals.iloc[0])(group1), type(obs_vals.iloc[0])(group2)
    for g in (g1, g2):
        if not (obs_vals == g).any():
            raise ValueError(f"group '{g}' not found in adata.obs['{condition}']")
    np.random.seed(seed)
    keys = multiple_imputation_testing(adata, pred, calib_genes=adata.var_names, condition=condition, test=test,
                                       n_imputations=n_imputations, group1=g1, group2=g2,
                                       symmetric=symmetric, return_keys=True)
    out = _new_dir(output_dir, "tissue_mi_")
    table = pd.concat([adata.uns[k].iloc[0].rename(k.split("_")[-1]) for k in keys], axis=1)
    table.index.name = "gene"
    csv_path = out / "multiple_imputation_stats.csv"
    table.to_csv(csv_path)
    h5 = out / "adata_mi.h5ad"
    adata.write_h5ad(h5)
    return {"message": f"Multiple imputation {test} computed for {table.shape[0]} genes",
            "reference": REFERENCE,
            "artifacts": [{"description": "per-gene statistics", "path": str(csv_path.resolve())},
                          {"description": "AnnData with statistics in uns", "path": str(h5.resolve())}],
            "uns_keys": list(keys), "num_genes": int(table.shape[0]), "n_imputations": n_imputations}


@tissue_downstream_mcp.tool()
def tissue_detect_uncertain_cells(
    adata_path: Annotated[str, "h5ad with obsm predicted expression _lo/_hi prediction intervals"],
    imp_method: Annotated[str, "Imputation method prefix, e.g. 'spage'"] = "spage",
    proportion: Annotated[str, "Fraction (0-1) of most uncertain cells to drop, or 'otsu' for automatic threshold"] = "otsu",
    stratification_column: str | None = Field(None, description="Optional adata.obs column to stratify dropping by"),
    output_dir: str | None = Field(None, description="Base output directory; a fresh subdirectory is created"),
) -> dict:
    """Select confident cells by dropping those with the largest prediction-interval widths.
    Input is a calibrated h5ad; output is a CSV of kept/dropped cells and a filtered h5ad.
    """
    from tissue.downstream import detect_uncertain_cells

    adata = _read(adata_path)
    pred = _check_obsm(adata, imp_method)
    X = adata.obsm[pred + "_hi"].values - adata.obsm[pred + "_lo"].values
    keep = np.asarray(detect_uncertain_cells(X, proportion=_proportion(proportion),
                                             stratification=_strat(adata, stratification_column)))
    out = _new_dir(output_dir, "tissue_detect_")
    mask = np.zeros(adata.n_obs, dtype=bool)
    mask[keep] = True
    df = pd.DataFrame({"cell": adata.obs_names, "index": np.arange(adata.n_obs), "keep": mask})
    csv_path = out / "cell_keep_status.csv"
    df.to_csv(csv_path, index=False)
    h5 = out / "adata_filtered.h5ad"
    adata[mask].copy().write_h5ad(h5)
    return {"message": f"Kept {int(mask.sum())} of {adata.n_obs} cells", "reference": REFERENCE,
            "artifacts": [{"description": "keep status per cell", "path": str(csv_path)},
                          {"description": "filtered AnnData", "path": str(h5.resolve())}],
            "n_cells": int(adata.n_obs), "n_kept": int(mask.sum()), "n_dropped": int((~mask).sum())}


@tissue_downstream_mcp.tool()
def tissue_compute_filtered_pca(
    adata_path: Annotated[str, "h5ad with obsm predicted expression _lo/_hi prediction intervals"],
    imp_method: Annotated[str, "Imputation method prefix, e.g. 'spage'"] = "spage",
    proportion: Annotated[str, "Fraction (0-1) of most uncertain cells to drop, or 'otsu'"] = "otsu",
    stratification_column: str | None = Field(None, description="Optional adata.obs column to stratify dropping by"),
    n_components: Annotated[int, "Number of principal components"] = 15,
    scale: Annotated[bool, "Standardize genes before PCA"] = True,
    normalize: Annotated[bool, "Normalize PI width by absolute predicted expression"] = False,
    output_dir: str | None = Field(None, description="Base output directory; a fresh subdirectory is created"),
) -> dict:
    """Run PCA fit only on confident cells chosen by TISSUE filtering, projecting all cells.
    Input is a calibrated h5ad; output is a PC matrix CSV, kept-cell CSV and updated h5ad.
    """
    from tissue.downstream import filtered_PCA

    adata = _read(adata_path)
    pred = _check_obsm(adata, imp_method)
    keep = np.asarray(filtered_PCA(adata, imp_method, proportion=_proportion(proportion),
                                   stratification=_strat(adata, stratification_column),
                                   n_components=n_components, scale=scale, normalize=normalize,
                                   return_keep_idxs=True))
    out = _new_dir(output_dir, "tissue_fpca_")
    pcs = pd.DataFrame(adata.obsm[f"{pred}_PC{n_components}_"], index=adata.obs_names,
                       columns=[f"PC{i + 1}" for i in range(n_components)])
    pc_path = out / "filtered_pca.csv"
    pcs.to_csv(pc_path)
    keep_path = out / "kept_cells.csv"
    pd.DataFrame({"index": keep, "cell": adata.obs_names[keep]}).to_csv(keep_path, index=False)
    h5 = out / "adata_filtered_pca.h5ad"
    adata.write_h5ad(h5)
    return {"message": f"Filtered PCA with {n_components} components; {len(keep)} cells used for fitting",
            "reference": REFERENCE,
            "artifacts": [{"description": "PC coordinates for all cells", "path": str(pc_path)},
                          {"description": "kept cells used to fit PCA", "path": str(keep_path)},
                          {"description": "AnnData with PCs in obsm", "path": str(h5.resolve())}],
            "obsm_key": f"{pred}_PC{n_components}_", "n_kept": int(len(keep)), "pc_shape": list(pcs.shape)}


@tissue_downstream_mcp.tool()
def tissue_compute_weighted_pca(
    adata_path: Annotated[str, "h5ad with obsm predicted expression _lo/_hi prediction intervals"],
    imp_method: Annotated[str, "Imputation method prefix, e.g. 'spage'"] = "spage",
    pca_method: Annotated[Literal["wpca", "empca", "pca", "gwpca"], "Weighted PCA variant"] = "wpca",
    weighting: Annotated[Literal["uniform", "inverse_pi_width", "inverse_norm_pi_width", "inverse_residual", "inverse_norm_residual"],
                         "How weights are derived from prediction intervals"] = "inverse_norm_pi_width",
    n_components: Annotated[int, "Number of principal components"] = 15,
    scale: Annotated[bool, "Standardize genes before PCA"] = True,
    log_transform: Annotated[bool, "log1p transform weights"] = False,
    output_dir: str | None = Field(None, description="Base output directory; a fresh subdirectory is created"),
) -> dict:
    """Run PCA weighted by inverse prediction-interval width (wpca package).
    Input is a calibrated h5ad; output is a PC matrix CSV, weights array and updated h5ad.
    """
    from tissue.downstream import weighted_PCA

    adata = _read(adata_path)
    pred = _check_obsm(adata, imp_method)
    weights = weighted_PCA(adata, imp_method, pca_method=pca_method, weighting=weighting,
                           n_components=n_components, scale=scale, log_transform=log_transform,
                           return_weights=True)
    out = _new_dir(output_dir, "tissue_wpca_")
    pcs = pd.DataFrame(adata.obsm[f"{pred}_PC{n_components}_"], index=adata.obs_names,
                       columns=[f"PC{i + 1}" for i in range(n_components)])
    pc_path = out / "weighted_pca.csv"
    pcs.to_csv(pc_path)
    w_path = out / "weights.npy"
    np.save(w_path, np.asarray(weights))
    h5 = out / "adata_weighted_pca.h5ad"
    adata.write_h5ad(h5)
    return {"message": f"Weighted PCA ({pca_method}, {weighting}) with {n_components} components",
            "reference": REFERENCE,
            "artifacts": [{"description": "PC coordinates", "path": str(pc_path)},
                          {"description": "weights used", "path": str(w_path)},
                          {"description": "AnnData with PCs in obsm", "path": str(h5.resolve())}],
            "obsm_key": f"{pred}_PC{n_components}_", "pc_shape": list(pcs.shape)}
