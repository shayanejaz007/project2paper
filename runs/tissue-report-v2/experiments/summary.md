# Evidence summary

No new experiments were run (existing mode). Evidence comes from the saved validation of TISSUE (commit 2dd4bd2) on its bundled test data: hold out plp1, SpaGE prediction, 77% intervals (alpha 0.23, spanning 1-alpha; the README's "67%" is stale).

**Coverage (e2, e3, e20, e21).** plp1 interval coverage is 0.8599118942731278 against nominal 0.77 (difference 0.08991189427312773). The mean over calibration genes is 0.7886883615176922. So for this one gene the intervals cover above nominal; the calibration-gene mean is near nominal.

**Exact reproduction (e4-e7, e11-e13, table t1).** The direct run (A), agent tutorial execution (B) and agent-built MCP tools (C) agree on every per-cell prediction and interval bound for all 3405 cells (max abs difference 0.0) and on all five metrics (Pearson r 0.3096940521625914, Spearman 0.20729669546927226, MAE 2.3958904145983775, median width 7.262452678301736). Both environments used identical package versions, so this is expected, not a robustness test.

**Negative control (e15-e19, e22).** Changing the CV seed from 444 to 7 changes interval bounds by up to 1.211189086494925, coverage to 0.8575624082232012, and the comparison flags it as detected. Predictions stay identical (the plp1 prediction does not use the CV folds).

**Pipeline failures (e27-e36, table t3).** Run 1 failed the workflow integrity check (SHA-256 mismatch on environment-requirements.txt, i.e. a later stage changed a file it did not own); wpca 0.1 was omitted from the environment. Run 2, with enforced ownership and a fixed environment step (wpca, harmonypy, spatialde installed), passed; it was paused twice by a provider usage limit. Run 1 used 16 attempts / 2.2478 USD; run 2 used 19 attempts / 2.6293 USD.

**Not supported.** Anything beyond one gene, one dataset, one method; Tangram/gimVI (not installed); comparison to published numbers (none exist); a controlled effect of file ownership. See `not_supported` in evidence.json. No figures were made; the tables carry the results.
