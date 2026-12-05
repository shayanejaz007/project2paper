# Brief: reproducing TISSUE's calibrated prediction intervals, directly and through an agent-built pipeline

## What this is
A course-project reproduction study, not a new method. TISSUE (Sun et al., Nature Methods 2024, doi:10.1038/s41592-024-02184-y; code in `project/`, commit 2dd4bd2) estimates calibrated uncertainty for gene expression predicted into single-cell spatial transcriptomics data (base predictors SpaGE, Tangram, gimVI). It outputs per-cell, per-gene conformal prediction intervals and uses them downstream (multiple-imputation testing, filtered and weighted PCA). All credit for TISSUE belongs to its authors; nothing here is a new method.

Two questions on TISSUE's bundled test data: (1) do the calibrated intervals for a held-out gene cover its measured expression at or above nominal level; (2) does a pipeline built by a multi-agent workflow (project2paper's paper2mcp, adapted from Paper2Agent, Miao et al.) reproduce a direct run exactly.

## How TISSUE works (`project/tissue`)
- `main.py` (1065 lines): loading and graph building (`build_spatial_graph`, fixed_radius), `predict_gene_expression` (SpaGE, kNN, Tangram, gimVI; cross-validation over genes, `random_seed=444` default), `get_grouping` (kmeans_gene_cell: k clusters of genes, k2 of cells; KMeans random_state=444), `conformalize_prediction_interval` (calibration scores from held-out calibration genes, spatially weighted cell-centred variability as uncertainty score, per-group conformal quantiles at `alpha_level`).
- `downstream.py` (1012 lines): `multiple_imputation_testing`, `weighted_PCA`, `filtered_PCA`, `detect_uncertain_cells`.
- Only squidpy>=1.2.3 is a hard dependency; `requirements.txt` has five optional packages commented out (wpca, tangram-sc, harmonypy, scvi-tools, spatialde). README targets Python 3.8. `test.py` and `tests/data` (Spatial_count.txt, Locations.txt, scRNA_count.txt) ship with it.

## The experiment (`sources/results`)
Input: 3405 spatial cells, 1000 scRNA-seq cells, 32 shared genes. Hold out plp1; SpaGE (10 folds, n_pv=10); fixed_radius graph (15 neighbours); kmeans_gene_cell (k=4, k2=2); alpha 0.23. **Nominal coverage is 0.77 (1 - 0.23), as in `metrics.json` and `VALIDATION.md`; the author's note says "67%", which does not match alpha 0.23. The paper should state 77%.**

Three computations: A direct run (`tissue_direct_run.py`, README Tutorials 1+2, no agents); B agent tutorial execution; C agent-built MCP tools called through a FastMCP client. `compare_runs.py` matches cells by name.

Results (`comparison/comparison.json`, `direct_run/metrics.json`): A, B and C agree on all five metrics and per cell (max abs diff 0.0 for predictions and bounds, tolerance 1e-9): Pearson r 0.3097, Spearman 0.2073, MAE 2.3959, plp1 coverage 0.8599 (nominal 0.77), median width 7.2625. Coverage over the 31 calibration genes is 0.7887. Negative control (CV seed 7 instead of 444): predictions unchanged, bounds differ by up to 1.21, coverage 0.8576, difference detected. Reading: intervals are conservative for plp1; the point predictor is weak (r about 0.31). `predict_gene_expression` seeds its own CV split, so results are deterministic and the direct script's `--seed` has no effect.

Environments: Python 3.10.22, numpy 1.22.4, scipy 1.13.1, scikit-learn 1.7.2, scanpy 1.9.8, squidpy 1.2.3, anndata 0.10.5.post1, pandas 2.3.3, identical for A and B/C.

## The pipeline and its failures (`sources/results/pipeline_evidence`)
Stages (from the run status files): prepare workspace, route detection, environment, scan, review selection, execute (tutorial executors), merge, implement (tool implementers), verify (independent test verifiers), integrate, runtime, package, accept delivery. Agents are logged in `agent-runs.json` with SHA-256 hashes of artifacts, and a "paper2agent-workflow" validator checks ledger consistency. It validates recorded state, not scientific correctness. Describe only mechanisms visible in these reports.
- Run 1: validator FAILED (`run1_verify_workflow.json`): SHA-256 mismatch on `reports/environment-requirements.txt` (recorded a6d0a5c7..., current 53984727...). `run1_wpca_evidence.md`: the environment agent left out wpca (commented out in requirements), the executor side-installed wpca==0.1 into a `_deps` directory, the verifier found `tissue_compute_weighted_pca` failing in the real environment, and a later stage changed a file it did not own. The stage log shows 16 attempts, 16 assignments, $2.2478, 2,508,414 tokens; environment was Python 3.11.
- Fix: enforced file ownership and a corrected environment step (Python 3.10.22, wpca==0.1, harmonypy 0.0.6, spatialde 1.1.3; `run2_environment_manager_results.md`). Run 2 validator passed (19 attempts, 16 assignments, $2.6293, 3,434,066 tokens). A provider 5-hour usage limit blocked two executor tasks (`run2_usage_limit_blocks.txt`); both succeeded on attempt 2.
- Tangram and gimVI were deliberately not installed, so not validated. Run-1 downstream verifier: 30 tests, 30 pass. Task names differ between runs (run 1: tissue_upstream_test, tissue_downstream_readme; run 2: readme_upstream, test_downstream).
- Six MCP tools (manifest): predict, calibrate intervals, multiple-imputation test, detect uncertain cells, filtered PCA, weighted PCA.

## Novelty (honest)
None for TISSUE. The contribution is an independent coverage check, a three-way exact-agreement test with a working negative control, and a documented account of an agent wrapper pipeline's coordination design and first-run failure.

## Measurable by running
`compare_runs.py` and `tissue_direct_run.py` (commands in `VALIDATION.md`, "Reproduce"). Other genes, datasets, Tangram/gimVI, and version robustness are unmeasured.

## Reviewer attacks
One gene, one dataset, one method. Coverage 0.86 on one gene says little about marginal guarantees. Identical environments plus seeded determinism make exact equality expected, a weak test of the pipeline. The reference is our own direct run; no published numbers exist. Two pipeline runs, no repeats. Weak predictor. The 67% versus 77% nominal level must be stated correctly.
