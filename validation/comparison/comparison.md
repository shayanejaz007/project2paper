| Metric | A: direct run | B: agent tutorial execution | C: agent-built MCP tools | max abs diff |
|---|---|---|---|---|
| pearson_r | 0.309694 | 0.309694 | 0.309694 | 0.0e+00 |
| spearman_rho | 0.207297 | 0.207297 | 0.207297 | 0.0e+00 |
| mae | 2.395890 | 2.395890 | 2.395890 | 0.0e+00 |
| pi_coverage_target_gene | 0.859912 | 0.859912 | 0.859912 | 0.0e+00 |
| pi_width_median | 7.262453 | 7.262453 | 7.262453 | 0.0e+00 |

| Per-cell comparison | max abs diff | identical (tol 1e-9) |
|---|---|---|
| A_vs_B actual | 0.0e+00 | True |
| A_vs_B pred | 0.0e+00 | True |
| A_vs_B lo | 0.0e+00 | True |
| A_vs_B hi | 0.0e+00 | True |
| A_vs_C pred | 0.0e+00 | True |
| A_vs_C lo | 0.0e+00 | True |
| A_vs_C hi | 0.0e+00 | True |

Negative control (agent tools with random_seed=7 instead of TISSUE's default 444): differences detected = True; pred max abs diff 0, lo max abs diff 1.21, hi max abs diff 1.21; Pearson r 0.309694, PI coverage 0.857562.
