# TISSUE MCP server

MCP (stdio, FastMCP 4.0.3) server wrapping selected workflows of the TISSUE research package
(Sun et al., "Statistical method scales spatial transcriptomics..."; https://github.com/sunericd/TISSUE),
pinned to commit `2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf`. The scientific code is the upstream
`tissue-sc` package, installed from that commit; this server only validates inputs, calls
`tissue.main` / `tissue.downstream`, and writes result files.

## Scope
Six tools: predicted gene expression for spatial data with calibrated uncertainty (README tutorials 1-2)
and downstream analysis using the intervals (tutorials 3-6 as in upstream `test.py`).
Not wrapped: other upstream functionality (plotting, benchmarking, other pipelines). The Tangram and
scVI/torch-based imputation backends are not in `requirements.txt` and were not tested
(`method="tangram"` in `tissue_predict_gene_expression` will fail unless you install them).

## Tested runtime
- Python 3.10.22 on Windows 11 (win32); other platforms untested.
- `git` and network access to github.com are required during installation (tissue-sc is installed from the pinned commit).
- No credentials, GPU or external data/model downloads are needed. Input data are supplied by the caller.

## Install (run from the extracted `TISSUE-mcp/` folder)
```
python -m venv .venv            # Python 3.10
# Windows:  .venv\Scripts\python -m pip install -r requirements.txt
# Linux/macOS: .venv/bin/python -m pip install -r requirements.txt
```
(Or `uv venv --python 3.10 && uv pip install -r requirements.txt`.) No permission-restoration step is needed.

## Start
From the extracted folder, with the venv interpreter:
```
.venv\Scripts\python TISSUE_mcp.py        # Windows
.venv/bin/python TISSUE_mcp.py            # Linux/macOS
```
The server speaks MCP over stdio. Register it in a client with command = that interpreter and args = [absolute path to `TISSUE_mcp.py`]
(for a CLI client, check `fastmcp install <client> --help` in your installed environment for exact syntax; registration was not performed).

## Tools
All tools return `{message, reference, artifacts:[{description,path}], ...}`. Each call creates a fresh
subdirectory under `output_dir` (system temp dir if empty/omitted), so repeated calls do not overwrite earlier results.
Compose tools by passing an artifact path from one as input to the next.

1. `tissue_predict_gene_expression` — baseline imputation + CV for held-out genes.
   Required: `spatial_counts_path` (cells x genes text), `spatial_loc_path`, `rnaseq_counts_path` (genes x cells text), `target_genes` (list; must exist in scRNAseq).
   Optional: `method` (`spage` default, `knn`, `tangram` untested), `n_folds`=10, `n_pv`=10, `knn_n_neighbors`=50, `lowercase_gene_names`=true, `normalize_rnaseq`=true, `random_seed`=444, `output_dir`.
   Output: h5ad with `obsm['<method>_predicted_expression']`.
2. `tissue_calibrate_prediction_intervals` — spatial graph, cell-centric uncertainty, conformal intervals.
   Required: `adata_path` (h5ad from tool 1). Optional: `predicted_key`=`spage_predicted_expression`, `alpha_level`=0.23, `graph_method`=`fixed_radius`, `n_neighbors`=15, `grouping_method`=`kmeans_gene_cell`|`none`, `k`=4, `k2`=2, `compute_wasserstein`=false, `output_dir`.
   Output: `calibrated.h5ad` (`_lo`/`_hi` obsm) and `interval_widths.csv`.
3. `tissue_test_multiple_imputation` — per-gene two-group test.
   Required: `adata_path` (calibrated h5ad), `condition` (obs column), `group1`, `group2`. Optional: `imp_method`=`spage`, `n_imputations`=100, `test`=`ttest`|`wilcoxon_greater`|`wilcoxon_less`, `symmetric`=false, `seed`=0, `output_dir`.
   Output: `multiple_imputation_stats.csv`, `adata_mi.h5ad`.
4. `tissue_detect_uncertain_cells` — drop most uncertain cells.
   Required: `adata_path`. Optional: `imp_method`, `proportion` (fraction 0-1 or `otsu`, default `otsu`), `stratification_column`, `output_dir`.
   Output: `cell_keep_status.csv`, `adata_filtered.h5ad`.
5. `tissue_compute_filtered_pca` — PCA fit on confident cells.
   Required: `adata_path`. Optional: `imp_method`, `proportion`=`otsu`, `stratification_column`, `n_components`=15, `scale`=true, `normalize`=false, `output_dir`.
   Output: `filtered_pca.csv`, `kept_cells.csv`, `adata_filtered_pca.h5ad`.
6. `tissue_compute_weighted_pca` — PCA weighted by inverse interval width.
   Required: `adata_path`. Optional: `imp_method`, `pca_method`=`wpca`|`empca`|`pca`|`gwpca`, `weighting`=`inverse_norm_pi_width` (also `uniform`, `inverse_pi_width`, `inverse_norm_residual`, `inverse_residual`), `n_components`=15, `scale`=true, `log_transform`=false, `output_dir`.
   Output: `weighted_pca.csv`, `weights.npy`, `adata_weighted_pca.h5ad`.

Tools 3-6 require an h5ad that already holds the predicted obsm key and its `_lo`/`_hi` intervals (output of tool 2).

## Validation performed and limits
- Build workspace: independent verifiers ran real MCP/pytest checks against upstream README/test.py reference results for each tool (reference agreement, changed inputs, error cases).
- Clean Python 3.10.22 venv built from this `requirements.txt` (install and `pip check` passed): the MCP stdio verifier passed 19/19 acceptance cases covering all 6 tools.
- Extraction/relocation of this ZIP is checked separately by an independent delivery verifier.
- Validated only on the upstream tutorial datasets and small variants; selected-tool correctness does not establish whole-repository or paper-result reproduction. Linux/macOS, GPU and the tangram/scVI backends were not tested.

Upstream TISSUE is MIT licensed; see `LICENSE_TISSUE`.
