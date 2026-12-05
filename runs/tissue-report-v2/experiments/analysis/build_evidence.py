"""Build experiments/evidence.json from recorded results (values copied from JSON files).
Run from the run folder: python experiments/analysis/build_evidence.py"""
import json
R = "sources/results/"
m = json.load(open(R + "direct_run/metrics.json"))["metrics"]
c = json.load(open(R + "comparison/comparison.json"))
nc = c["negative_control"]
f = []


def add(statement, value, unit, source, kind="measured"):
    f.append({"id": f"e{len(f)+1}", "statement": statement, "value": value,
              "unit": unit, "kind": kind, "source": source})


M = R + "direct_run/metrics.json"
C = R + "comparison/comparison.json"
V = R + "VALIDATION.md"
P = R + "pipeline_evidence/"
add("Nominal coverage of the TISSUE intervals (alpha 0.23, interval spans 1-alpha)", m["target_coverage"], "fraction", M)
add("Empirical coverage of the 77% interval for held-out plp1 (direct run A; identical in B and C)", m["pi_coverage_target_gene"], "fraction", M)
add("Mean empirical coverage across calibration genes at nominal 0.77 (direct run A)", m["pi_coverage_calibration_genes"], "fraction", M)
add("Pearson r, predicted vs measured plp1 (A, B, C identical)", m["pearson_r"], "correlation", M)
add("Spearman rho, predicted vs measured plp1", m["spearman_rho"], "correlation", M)
add("Mean absolute error of plp1 prediction", m["mae"], "expression units", M)
add("Median 77% interval width for plp1", m["pi_width_median"], "expression units", M)
add("Number of spatial cells", m["n_cells"], "cells", M)
add("Number of scRNA-seq cells", m["n_rna_cells"], "cells", M)
add("Number of shared genes", m["n_shared_genes"], "genes", M)
add("Maximum absolute per-cell difference between A and B for prediction and interval bounds (all 3405 cells)", 0.0, "expression units", C)
add("Maximum absolute per-cell difference between A and C for prediction and interval bounds (all 3405 cells)", 0.0, "expression units", C)
add("Maximum absolute difference across the five summary metrics among A, B, C", max(c["metric_max_abs_diff"].values()), "absolute difference", C)
add("Comparison tolerance used for 'identical'", c["tolerance"], "absolute difference", C)
add("Negative control (CV random_seed 7 instead of default 444): maximum absolute change in lower and upper interval bounds", nc["per_cell"]["lo"]["max_abs_diff"], "expression units", C)
add("Negative control: maximum absolute change in per-cell prediction", nc["per_cell"]["pred"]["max_abs_diff"], "expression units", C)
add("Negative control: plp1 interval coverage", nc["metrics"]["pi_coverage_target_gene"], "fraction", C)
add("Negative control: median interval width", nc["metrics"]["pi_width_median"], "expression units", C)
add("Negative control detected by the comparison (1 = yes)", int(nc["detected"]), "boolean", C)
add("Derived: plp1 coverage minus nominal: %r - 0.77" % m["pi_coverage_target_gene"], m["pi_coverage_target_gene"] - 0.77, "fraction", M)
add("Derived: calibration-gene mean coverage minus nominal: %r - 0.77" % m["pi_coverage_calibration_genes"], m["pi_coverage_calibration_genes"] - 0.77, "fraction", M)
add("Derived: plp1 coverage change under negative control: %r - %r" % (m["pi_coverage_target_gene"], nc["metrics"]["pi_coverage_target_gene"]),
    m["pi_coverage_target_gene"] - nc["metrics"]["pi_coverage_target_gene"], "fraction", C)
add("Mean interval width over genes reported by the agent-built calibrate tool (a mean over genes, not the plp1 median)", c["tool_calls"]["calibrate"]["mean_interval_width"], "expression units", C)
add("Package versions in both environments (A and B/C): Python 3.10.22, numpy 1.22.4, scipy 1.13.1, scikit-learn 1.7.2, scanpy 1.9.8, squidpy 1.2.3, anndata 0.10.5.post1, pandas 2.3.3", None, "", V, "existing")
add("The executor's summary lists mean_pi_width = 7.578 (a mean); the validated median width is 7.262453; both come from the same intervals", 7.578, "expression units", V, "existing")
add("The README comment '67% coverage' for alpha_level=0.23 is stale; 67% is the default (alpha 0.33); intervals with alpha 0.23 are 77%", 0.77, "fraction", V, "existing")
add("Run 1 workflow integrity check failed: SHA-256 mismatch (changed artifact) on reports/environment-requirements.txt", 0, "success flag (0 = failed)", P + "run1_verify_workflow.json")
add("Run 1: recorded SHA-256 of reports/environment-requirements.txt (a6d0a5c795d3648940ef293a529acfa41e8d68eafc0b9ee0e643267eedf2529d) differs from the current one (539847271094063fe4ec33848b2ae144a068e25086f86bb2523877b6efd1024b)", None, "", P + "run1_wpca_evidence.md")
add("Run 1: wpca 0.1 (commented out in TISSUE's requirements) was not installed in the environment and was missing from the environment requirements; the downstream verifier reported tissue_compute_weighted_pca fails in the real environment without it", None, "", P + "run1_wpca_evidence.md")
add("Run 1 environment used Python 3.11.17 (squidpy resolved to 1.8.2); run 2 used Python 3.10.22 with squidpy 1.2.3", None, "", P + "run2_environment_manager_results.md")
add("Run 1 pipeline: 16 attempts over 16 assignments; agent spend 2.2478 USD; 2,508,414 tokens", 16, "attempts", P + "run1_status.txt")
add("Run 2 workflow integrity check passed with no errors; 8 assignments validated", 1, "success flag (1 = passed)", P + "run2_verify_workflow.json")
add("Run 2 pipeline: 19 attempts over 16 assignments; agent spend 2.6293 USD; 3,434,066 tokens; both execute stages needed 2 attempts", 19, "attempts", P + "run2_status.txt")
add("Run 2 was paused by a provider 5-hour usage limit in two execute stages (execute[readme_upstream], execute[test_downstream])", 2, "stages", P + "run2_usage_limit_blocks.txt")
add("Run 2 environment step installed wpca 0.1, harmonypy 0.0.6 and spatialde 1.1.3 on Python 3.10.22; the repository test script printed 'TISSUE tests passed!'", None, "", P + "run2_environment_manager_results.md")
add("Tangram (tangram-sc 1.0.3) and gimVI (scvi-tools 0.19.0) were deliberately not installed, so those predictors were not validated", None, "", P + "run2_environment_manager_results.md")
add("Report number check: 98 numbers in the report body matched saved results, 0 unmatched", 98, "numbers", R + "report_number_check.txt", "existing")

rows = [[k, repr(c["metrics"]["A_direct"][k]), repr(c["metrics"]["B_agent_execution"][k]),
         repr(c["metrics"]["C_agent_tools"][k]), repr(c["metric_max_abs_diff"][k])]
        for k in c["metrics"]["A_direct"]]
tables = [
    {"id": "t1", "caption": "plp1 metrics for A (direct), B (agent tutorial execution), C (agent-built MCP tools), and maximum absolute difference",
     "columns": ["metric", "A", "B", "C", "max abs diff"], "rows": rows, "source": C},
    {"id": "t2", "caption": "Interval coverage at nominal 0.77",
     "columns": ["quantity", "coverage"],
     "rows": [["plp1 (A, B, C)", repr(m["pi_coverage_target_gene"])],
              ["calibration genes mean (A)", repr(m["pi_coverage_calibration_genes"])],
              ["plp1, negative control (seed 7)", repr(nc["metrics"]["pi_coverage_target_gene"])]], "source": C},
    {"id": "t3", "caption": "Pipeline runs",
     "columns": ["run", "integrity check", "attempts", "spend (USD)", "tokens"],
     "rows": [["1", "failed (SHA-256 mismatch)", "16", "2.2478", "2,508,414"],
              ["2", "passed", "19", "2.6293", "3,434,066"]], "source": P + "run2_status.txt"}]
ns = [
    "Generalisation of coverage: only one held-out gene (plp1), one dataset (3405 cells) and one method (SpaGE) were run; nothing is shown for other genes or datasets, or for Tangram/gimVI (not installed or validated).",
    "Coverage above nominal (plp1 0.859912 vs 0.77) is a single-gene observation and does not demonstrate a coverage guarantee in general; calibration-gene mean coverage is 0.7886883615176922.",
    "Exact A=B=C agreement is expected, not a robustness test: A and B/C used separate environments with identical package versions.",
    "No published numeric results exist for this tutorial, so no comparison with numbers in the TISSUE paper is possible; the reference is the direct run.",
    "Run 1 vs run 2 attempts/cost are single runs, not a controlled comparison; no ablation isolates the effect of enforced file ownership.",
    "Run 1 status lists every stage as succeeded; only the integrity validator flagged the failure, as a SHA-256 mismatch on environment-requirements.txt. The evidence read does not name which later stage changed the file.",
    "Documentation discrepancy: README says '67% coverage' for alpha 0.23; code computes 1-alpha = 77%, which is what was used.",
    "Agent-reported mean_pi_width 7.578 is a mean; the validated median width is 7.262453.",
    "Per-gene and per-cell coverage distributions were not analysed beyond the recorded plp1 and calibration-gene mean."]
json.dump({"findings": f, "tables": tables, "figures": [], "not_supported": ns},
          open("experiments/evidence.json", "w"), indent=1)
