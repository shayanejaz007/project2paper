# Project brief: reproduction of TISSUE calibrated intervals, and an agent-built pipeline

## 1. What it is
The project under study is TISSUE (Sun et al., Nature Methods 2024, doi:10.1038/s41592-024-02184-y), a Python package (`project/tissue/`, commit 2dd4bd2) that adds calibrated prediction intervals to predicted spatial gene expression (SpaGE, Tangram, gimVI imputation from scRNA-seq). This report is a course-project **reproduction study**, not a new method; TISSUE is credited entirely to its authors. Research question: on the bundled test data, do TISSUE's 77% intervals cover the held-out gene's measured expression at or above nominal, and does an agent-built pipeline reproduce a direct run exactly? The pipeline is project2paper's paper2mcp workflow (adapted from Paper2Agent), which inspected the repo, built an environment, executed tutorials, wrapped TISSUE as six MCP tools with independent verifiers, and validated a clean install.

## 2. How it works
TISSUE code: `tissue/main.py` (1065 lines: `load_paired_datasets`, `preprocess_data`, `predict_gene_expression` with a self-seeded CV split `random_seed=444`, `build_spatial_graph`, `conformalize_spatial_uncertainty`, `conformalize_prediction_interval`), `tissue/downstream.py` (multiple-imputation testing, filtered and weighted PCA), `tissue/SpaGE/`. Mechanism: cross-validated predictions on held-in genes give residuals; cells are grouped (`kmeans_gene_cell`, k=4, k2=2) using spatial-neighbourhood uncertainty features on a fixed-radius graph (15 neighbours); per-group conformal scores give an interval spanning 1-alpha coverage.

Validation design (`sources/results/`): the same analysis (hold out plp1, SpaGE 10 folds, n_pv=10, alpha 0.23) computed three ways: A direct run (`tissue_direct_run.py`, README Tutorials 1+2, no agents); B agent tutorial execution; C agent-built MCP tools called via a FastMCP client. `compare_runs.py` matches cells by name and compares predictions and bounds. A negative control reruns the tools with CV seed 7 instead of 444.

Workflow structure (`pipeline_evidence/`): a coordinator runs stages (prepare_workspace, route_detection, environment, scan, review_selection, execute, merge_execution, implement, verify, integrate, runtime, package, accept_delivery) assigned to agents (environment_manager, tutorial_scanner, tutorial_executor, tool_implementer, test_verifier, delivery_verifier). Each agent owns specific files; a ledger records artifacts with SHA-256 hashes; a workflow validator checks the recorded state; verifiers are separate agents from implementers.

## 3. What is new
Nothing about TISSUE or its results is claimed as new. The defensible contributions of the report are: (i) an independent coverage check on the bundled data with an exact three-way equivalence comparison and a negative control showing the comparison can fail; (ii) a documented account of an agent pipeline's design (stages, file ownership, hash ledger, independent verifiers); (iii) an honest failure analysis of run 1 and the fixes it led to; (iv) the finding of the stale "67%" label in TISSUE's README.

## 4. Existing evidence
- `sources/results/comparison/comparison.json`, `comparison.md`: A, B, C identical per cell for all 3405 cells (max abs diff 0.0, tolerance 1e-9). plp1 metrics: Pearson 0.309694, Spearman 0.207297, MAE 2.395890, coverage 0.859912 (nominal 0.77), median width 7.262453.
- `direct_run/metrics.json`: coverage over calibration genes 0.788688.
- Negative control (seed 7): predictions identical, interval bounds differ by up to 1.21, coverage 0.857562, median width 7.127216.
- `pipeline_evidence/run1_verify_workflow.json`: run 1 failed with a SHA-256 mismatch on `reports/environment-requirements.txt` (a file changed after its owner recorded it). `run1_wpca_evidence.md`: the environment agent had omitted `wpca==0.1` (commented out in `project/requirements.txt` line 2); implementer, executor and verifier each flagged it. `run2_verify_workflow.json`: success true, 8 assignments passed. `run2_usage_limit_blocks.txt`: the 5-hour provider limit stopped two execute stages (each succeeded on attempt 2). `run1_status.txt`/`run2_status.txt`: 16 attempts, $2.2478, 2,508,414 tokens (run 1); 19 attempts, $2.6293, 3,434,066 tokens (run 2).
- `run2_environment_manager_results.md`: Python 3.10.22, squidpy 1.2.3, wpca 0.1 installed, repo `test.py` passes; Tangram and gimVI left out. `report_number_check.txt`: 98 report numbers matched saved results.

## 5. What could be measured
Mostly measured already; the paper should use recorded results. Possible reruns: `sources/results/tissue_direct_run.py --tissue-repo project --out DIR` (needs the pinned environment), `project/test.py` smoke test, `compare_runs.py` (needs the original run folders, probably unavailable). Cheap extra analyses on `direct_run/predictions.npz`: coverage by expression bin, width distribution (new numbers must be recorded as experiments).

## 6. Weak points
- One gene, one dataset, one method (SpaGE); coverage 0.86 vs 0.77 shows conservativeness for one gene, not a general guarantee; calibration-gene coverage 0.789 is close to nominal.
- Identical package versions in A and B/C, so exact equality is expected; it shows the wrapper adds no change, not robustness.
- The reference is our direct run, not published numbers (none exist for this tutorial).
- MCP downstream tools were verified on a synthetic condition fixture; single pipeline runs, so failure and cost data are anecdotal.
- Tangram/gimVI not installed or validated. The workflow validator checks consistency, not scientific correctness (its `scope` field says so).
- Modest predictive correlation (Pearson 0.31); coverage does not imply sharp intervals (median width 7.26).

## 7. Documentation vs code
- README line 259 comments "67% coverage" for `alpha_level=0.23`; README line 693 repeats it. Code: `conformalize_prediction_interval(..., alpha_level=0.33, ...)` default (`tissue/main.py` line 849); interval spans 1-alpha, so 0.23 gives 77% and 0.33 gives 67%. Use 77%.
- Run-1 executor said the tutorial is unseeded; code seeds CV in `predict_gene_expression` (`random_seed=444`, lines 280, 361), so runs repeat exactly. The seed affects calibration, not plp1 predictions (negative control).
- Run 1 environment used Python 3.11 (squidpy 1.8.2), run 2 used 3.10.22 (squidpy 1.2.3); the README asks for 3.8. Validated results come from run 2. The executor summary lists mean width 7.578; the table uses median 7.262.
