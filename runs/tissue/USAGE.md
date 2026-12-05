# TISSUE MCP server

MCP (stdio) server exposing five tools from [TISSUE](https://github.com/sunericd/TISSUE) (Transcriptome-wide Imputation of Spatial Single-cell Expression with calibrated uncertainty; package `tissue-sc`). It predicts unmeasured genes in spatial transcriptomics with SpaGE, calibrates cell-centric prediction intervals, and runs uncertainty-aware downstream analyses. The scientific code is the bundled upstream package in `repo/TISSUE` (MIT license, `repo/TISSUE/LICENSE`). Upstream reference revision: 2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf (the bundled copy has no git metadata).

## Supported scope
- Prediction method: **SpaGE only** for the upstream tools. Downstream tools accept any calibrated AnnData whose `obsm` has `{imp_method}_predicted_expression` and its `_lo`/`_hi` tables.
- Not delivered: other imputation methods (Tangram, scVI, gimVI, SpatialDE, harmonypy extras), the benchmark/experiment code, and other downstream analyses. Their optional dependencies are not installed or tested.

## Tested platform
Windows 11, CPython 3.11.17. Other OSes/Python versions were not tested. No GPU, credentials or external services are needed. Thread counts default to 1 and matplotlib uses the Agg backend.

## Installation
From the extracted package root (the folder containing this file), with `uv` installed:

```
uv venv --python 3.11 .venv
# Windows:  .venv\Scripts\activate      Linux/macOS:  source .venv/bin/activate
uv pip install -r src/requirements.txt
```
`pip install -r src/requirements.txt` also works. It must be run from the package root, because the last line installs the bundled `./repo/TISSUE`. Versions are pinned (e.g. fastmcp 4.0.3, scanpy 1.11.5, squidpy 1.8.2, wpca 0.1). `pywin32` lines apply only on Windows. No permission restoration is needed.

## Starting the server
From the package root:
```
.venv/Scripts/python src/TISSUE_mcp.py        # Linux/macOS: .venv/bin/python src/TISSUE_mcp.py
```
This speaks MCP over stdio. Configure an MCP client with `command` = the venv interpreter and `args` = `["<package root>/src/TISSUE_mcp.py"]`. Registration was not performed or tested; if you want `fastmcp install <client>`, check `fastmcp install <client> --help` in your environment for the syntax.

## Tools
Every tool takes an optional `output_dir` (base directory, created if missing; a fresh uniquely named subdirectory is made per call, so repeated calls do not overwrite) and returns `message`, `reference`, `artifacts` (list of `{description, path}` with absolute paths) and summary fields. Errors (missing files, missing columns/keys, unknown groups) are raised as tool errors.

1. **tissue_predict_spatial_gene_expression** – predict spatial expression of unmeasured genes with SpaGE.
   Required: `spatial_counts_path` (text file, cells x genes), `spatial_locations_path` (text file with X/Y columns), `rnaseq_counts_path` (text file, genes x cells), `target_genes` (list; must exist in scRNA data, case-insensitive). Optional: `n_folds`=3, `n_pv`=10.
   Output: `predicted_adata.h5ad` (with `obsm['spage_predicted_expression']`) and a CSV of predictions.
2. **tissue_calibrate_prediction_intervals** – spatial uncertainty scores and calibrated intervals.
   Required: `adata_path` (the h5ad from tool 1). Optional: `alpha_level`=0.33, `graph_method`=fixed_radius (fixed, radius, delaunay, delaunay_radius), `n_neighbors`=15, `k`=4, `k2`=2, `compute_wasserstein`=true.
   Output: `calibrated_adata.h5ad` and CSVs of uncertainty, groups and lo/hi intervals.
3. **tissue_test_differential_expression_multiple_imputation** – differential expression of predicted genes between cell groups using multiple imputation.
   Required: `data_path` (calibrated h5ad), `imp_method` (e.g. `spage`), `condition` (obs column), `group1`. Optional: `group2` (default: all other cells), `test` = ttest | wilcoxon_greater | wilcoxon_less, `n_imputations`=100, `symmetric`=false, `seed` (numpy global seed; unseeded by default).
   Output: `multiple_imputation_results.csv`.
4. **tissue_filter_uncertain_cells_pca** – drop the most uncertain cells and run PCA.
   Required: `data_path`, `imp_method`. Optional: `proportion`="0.05" or "otsu", `stratification_column`, `n_components`=15, `scale`=true, `normalize`=false.
   Output: `kept_cell_indices.csv`, `pca_all_cells.csv`, `pca_kept_cells.csv`.
5. **tissue_compute_weighted_pca** – PCA weighted by inverse prediction-interval width.
   Required: `data_path`, `imp_method`. Optional: `pca_method`=wpca (empca, pca, gwpca), `weighting`=inverse_norm_pi_width (uniform, inverse_pi_width), `n_components`=15, `scale`=true, `quantile_cutoff`, `binarize`=0.2, `binarize_ratio`=10, `log_transform`=false.
   Output: `weighted_pca.csv`, `weights.csv`.

Composition: tool 1 -> tool 2 -> tools 3, 4, 5 via the `.h5ad` path in the returned artifacts. Tools 3–5 can also take any compatible user-provided calibrated h5ad.

## Validation performed and limits
- Each tool was implemented from upstream calls, then independently verified against upstream reference results (upstream `test.py` data and README downstream tutorial data), with changed inputs and error cases.
- A real-stdio MCP verifier passed 13/13 acceptance cases covering all 5 tools in a fresh Python 3.11.17 environment built from `src/requirements.txt` (`uv pip check` clean).
- Package extraction and re-installation at a new location is checked separately by the delivery verifier.
- Test data are small; this establishes correctness of the selected tools on those inputs, not reproduction of the whole paper or repository. Large datasets, other platforms, and optional upstream methods were not exercised.
