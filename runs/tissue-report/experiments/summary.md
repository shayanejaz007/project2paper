# Evidence summary

**Scope.** Existing-results mode; no new experiments. One gene (plp1), the bundled TISSUE test data (3405 spatial cells, 1000 scRNA-seq cells, 32 shared genes), SpaGE, 67% intervals (alpha 0.23, nominal 0.77), TISSUE commit 2dd4bd2.

**Coverage.** The calibrated intervals cover measured plp1 expression in 0.859912 of cells (2928 of 3405), which is 0.089912 above nominal. The calibration genes average 0.788688, which is 0.018688 above nominal. On this dataset the intervals are conservative for plp1 and slightly above nominal on average. Point prediction is weak (Pearson r 0.309694, Spearman rho 0.207297, MAE 2.395890). Median interval width is 7.262453. This is one gene and one dataset, and no per-gene spread or confidence interval for coverage was recorded.

**Reproduction.** The direct run (A), agent tutorial execution (B) and agent-built MCP tools (C) agree exactly. The maximum absolute per-cell difference is 0.0 for predictions and interval bounds over 3405 cells, and all five metrics are equal (tolerance 1e-9). A negative control with CV seed 7 instead of 444 is detected: interval bounds shift by up to 1.211189, coverage becomes 0.857562, and point predictions are unchanged. Both environments used identical package versions, so identity is expected and does not test version robustness.

**Pipeline failures.** Run 1 failed the workflow integrity check (SHA-256 mismatch on environment-requirements.txt, a changed artifact). The reports also show wpca was missing from the environment, since TISSUE's requirements comment it out. Run 2 passed with 8 assignments, with wpca, harmonypy and spatialde installed. A provider 5-hour usage limit forced a second attempt for two executor stages. Run 1 cost 2.2478 USD and 2,508,414 tokens; run 2 cost 2.6293 USD and 3,434,066 tokens.

**Not shown.** Tangram/gimVI, other genes or datasets, comparison with published numbers, version sensitivity, and accuracy beyond agreement between computations. No figures were made (matplotlib unavailable; tables suffice).
