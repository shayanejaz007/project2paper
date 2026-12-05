"""Builds experiments/evidence.json from existing results in sources/results.
Run from the run folder: python experiments/analysis/build_evidence.py"""
import json

M = "sources/results/direct_run/metrics.json"
C = "sources/results/comparison/comparison.json"
P = "sources/results/pipeline_evidence/"
D = "experiments/analysis/build_evidence.py"

m = json.load(open(M))["metrics"]
c = json.load(open(C))
cov = m["pi_coverage_target_gene"]
cal = m["pi_coverage_calibration_genes"]
nc = c["negative_control"]


def f(i, s, v, u, k, src):
    return {"id": i, "statement": s, "value": v, "unit": u, "kind": k, "source": src}


F = [
    f("e1", "Held-out plp1 prediction-interval coverage in the direct run (nominal 0.77, alpha 0.23), 3405 cells", cov, "fraction", "existing", M),
    f("e2", "Nominal coverage target for the intervals (1 - alpha, alpha 0.23)", m["target_coverage"], "fraction", "existing", M),
    f("e3", "Mean coverage of the calibration genes (nominal 0.77)", cal, "fraction", "existing", M),
    f("e4", "Median prediction-interval width for plp1", m["pi_width_median"], "expression units", "existing", M),
    f("e5", "Pearson r between predicted and measured plp1", m["pearson_r"], "r", "existing", M),
    f("e6", "Spearman rho between predicted and measured plp1", m["spearman_rho"], "rho", "existing", M),
    f("e7", "Mean absolute error of the plp1 prediction", m["mae"], "expression units", "existing", M),
    f("e8", "Derived: plp1 coverage minus nominal = %r - 0.77" % cov, cov - 0.77, "fraction", "measured", D),
    f("e9", "Derived: calibration-gene coverage minus nominal = %r - 0.77" % cal, cal - 0.77, "fraction", "measured", D),
    f("e10", "Derived: number of plp1 cells inside their interval = coverage x 3405", round(cov * 3405), "cells", "measured", D),
    f("e11", "Maximum absolute per-cell difference between A (direct) and B (agent tutorial execution) for actual, pred, lo, hi", 0.0, "abs diff", "existing", C),
    f("e12", "Maximum absolute per-cell difference between A (direct) and C (agent-built MCP tools) for pred, lo, hi", 0.0, "abs diff", "existing", C),
    f("e13", "Comparison tolerance for identical", c["tolerance"], "abs diff", "existing", C),
    f("e14", "Number of cells compared per quantity", c["n_cells"], "cells", "existing", C),
    f("e15", "Negative control (CV random_seed 7 instead of default 444): max abs difference in interval bounds lo and hi", nc["per_cell"]["lo"]["max_abs_diff"], "abs diff", "existing", C),
    f("e16", "Negative control: max abs difference in point predictions (unchanged)", nc["per_cell"]["pred"]["max_abs_diff"], "abs diff", "existing", C),
    f("e17", "Negative control: plp1 interval coverage", nc["metrics"]["pi_coverage_target_gene"], "fraction", "existing", C),
    f("e18", "Negative control: median interval width", nc["metrics"]["pi_width_median"], "expression units", "existing", C),
    f("e19", "Derived: coverage change under negative control = %r - %r" % (cov, nc["metrics"]["pi_coverage_target_gene"]), cov - nc["metrics"]["pi_coverage_target_gene"], "fraction", "measured", D),
    f("e20", "Pipeline run 1: workflow integrity check failed (success=false); recorded error: SHA-256 mismatch (changed artifact) for reports/environment-requirements.txt; 0 assignments passed", 0, "passed assignments", "existing", P + "run1_verify_workflow.json"),
    f("e21", "Pipeline run 1: 16 attempts, total agent spend 2.2478 USD, 2,508,414 tokens", 2.2478, "USD", "existing", P + "run1_status.txt"),
    f("e22", "Pipeline run 2: workflow integrity check passed (success=true) with 8 passed assignments; 19 attempts over 16 assignments, spend 2.6293 USD, 3,434,066 tokens", 8, "passed assignments", "existing", P + "run2_verify_workflow.json"),
    f("e23", "Pipeline run 2: executor stages readme_upstream and test_downstream each needed 2 attempts after a 5-hour provider usage limit blocked the first attempts", 2, "attempts", "existing", P + "run2_usage_limit_blocks.txt"),
    f("e24", "Run 1 environment omitted wpca (commented out in TISSUE requirements); weighted_PCA failed in executor attempt 1 and the verifier reported wpca missing from the environment requirements. The run 2 environment installed wpca==0.1, harmonypy==0.0.6 and spatialde==1.1.3", 1, "environment fix", "existing", P + "run1_wpca_evidence.md"),
    f("e25", "Run 1 tissue_downstream verifier: 30 tests, all passing after one fix (an unknown group now raises an error)", 30, "tests", "existing", P + "run1_wpca_evidence.md"),
]

T = [
    {"id": "t1", "caption": "Computations A (direct run), B (agent tutorial execution) and C (agent-built MCP tools) for held-out plp1; values are identical in all three (max abs difference 0.0).",
     "columns": ["Metric", "A, B and C"],
     "rows": [["Pearson r", "0.309694"], ["Spearman rho", "0.207297"], ["Mean absolute error", "2.395890"],
              ["plp1 interval coverage (nominal 0.77)", "0.859912"], ["Median interval width", "7.262453"]],
     "source": "sources/results/comparison/comparison.md"},
    {"id": "t2", "caption": "Pipeline runs 1 and 2.",
     "columns": ["Run", "Integrity check", "Attempts", "Spend (USD)", "Tokens"],
     "rows": [["1", "failed (SHA-256 mismatch on environment requirements)", "16", "2.2478", "2,508,414"],
              ["2", "passed", "19", "2.6293", "3,434,066"]],
     "source": "sources/results/pipeline_evidence/run1_status.txt"},
]

NS = [
    "TISSUE's coverage behaviour in general: only one gene (plp1), one dataset (bundled test data) and one method (SpaGE) were evaluated; plp1 coverage above nominal is not evidence for other genes or data.",
    "Coverage at exactly the nominal level: plp1 coverage is above nominal, and the calibration-gene average is only slightly above it. No per-gene breakdown or confidence interval for coverage was recorded.",
    "Robustness across package versions: A and B/C used identical package versions, so identity is expected and does not test version sensitivity.",
    "Comparison with published numbers: none exist for this tutorial; the reference is the direct run of the published code.",
    "Tangram and gimVI predictions: not installed or validated.",
    "Accuracy of predictions: plp1 prediction is weak (Pearson r 0.309694); the comparison shows agreement between computations, not accuracy.",
    "Which stage edited the requirements file in run 1: the integrity check records a SHA-256 mismatch on reports/environment-requirements.txt but does not name the stage; attribution rests on the author's account.",
    "Cost comparison between runs is not controlled; run 2 also included usage-limit pauses and used a different Python version (3.10.22 vs 3.11.17).",
    "No figure was produced: matplotlib is not available in this environment and tables suffice.",
]

json.dump({"findings": F, "tables": T, "figures": [], "not_supported": NS}, open("experiments/evidence.json", "w"), indent=1)
