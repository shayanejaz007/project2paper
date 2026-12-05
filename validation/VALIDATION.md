# Validation: agent results vs a direct run of the TISSUE tutorial

## What is compared

One analysis, computed three ways on the same input:

| | Run | How |
|---|---|---|
| A | Direct run | `validation/tissue_direct_run.py`, the README Tutorial 1+2 code with no agents |
| B | Agent tutorial execution | paper2mcp's tutorial-executor output, `runs/tissue-run2/notebooks/readme_upstream/data/` |
| C | Agent-built MCP tools | the delivered server `runs/tissue-run2/src/TISSUE_mcp.py`, called through a FastMCP client |

- **Repository:** https://github.com/sunericd/TISSUE, commit `2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf`
- **Input:** the bundled `tests/data/` (`Spatial_count.txt`, `Locations.txt`, `scRNA_count.txt`), 3,405 spatial cells, 1,000 scRNA-seq cells and 32 shared genes
- **Analysis:** hold out *plp1*, predict it with SpaGE (10 folds, `n_pv`=10), build a fixed-radius spatial graph (15 neighbours), run TISSUE calibration (`kmeans_gene_cell`, k=4, k2=2) and compute 77% prediction intervals (alpha 0.23; the interval spans 1 − alpha)
- **Research question:** do TISSUE's calibrated prediction intervals cover the held-out gene's measured expression at, or above, their nominal level on this dataset?

## Result

Running `compare_runs.py` reports `VALIDATION PASSED`. A, B and C are identical: every per-cell prediction and interval bound for all 3,405 cells matches with a maximum absolute difference of 0.0, and all five metrics are the same.

| Metric | A, B and C |
|---|---|
| Pearson r (predicted vs measured *plp1*) | 0.309694 |
| Spearman rho | 0.207297 |
| Mean absolute error | 2.395890 |
| Prediction-interval coverage, *plp1* (nominal 0.77) | 0.859912 |
| Median interval width | 7.262453 |

Cells are matched by name, not by row order. Full numbers are in [comparison/comparison.md](comparison/comparison.md) and [comparison/comparison.json](comparison/comparison.json), and the plots are in [comparison/figure_comparison.png](comparison/figure_comparison.png).

## Negative control: the comparison can detect a difference

The same tools were run again with TISSUE's cross-validation seed changed from 444 to 7. The comparison reported differences:

- **Interval bounds:** they moved by up to 1.21.
- **Coverage:** it changed from 0.859912 to 0.857562.
- **Prediction:** it stayed identical. Predicting *plp1* doesn't use the cross-validation folds; only the calibration of the intervals does.

So "identical" above is a real finding, not a check that can't fail.

## Discrepancies and explanations

- **"Unseeded" in run 1:** run 1's executor reported that the README is unseeded apart from one call. In fact, `tissue.main.predict_gene_expression` seeds its own cross-validation split (`random_seed=444` by default). That is why repeated runs, and A, B and C, agree exactly. The `--seed` argument of the direct-run script has no effect on these results, which is shown by two identical seed-0 runs.
- **Coverage above nominal:** *plp1* coverage is 0.86 against a nominal 0.77. Across the calibration genes, coverage is 0.789. The intervals are conservative for this gene on this small dataset. That is consistent with conformal guarantees, which are lower bounds on average, but it is a single gene and a single dataset.
- **Agent-reported numbers:** the executor's own `summary.json` lists `mean_pi_width` = 7.578. That is the mean width; the table above shows the median, 7.262. Both come from the same intervals.
- **"67%" vs 77% intervals (a stale README comment):** TISSUE's README labels the tutorial's `conformalize_prediction_interval(..., alpha_level=0.23)` call "prediction interval for 67% coverage". The function's docstring says the interval spans 1 − alpha, and 67% is its *default* (alpha 0.33). With alpha 0.23 the intervals are therefore 77%. Our first drafts (the direct-run figure title, this file and the report notes) repeated the README's "67%". `validation/check_report_numbers.py` flagged it because 67 matched no saved value. The label is now corrected everywhere: in the report it is fixed by `report/build_report.py`, which adds a footnote. Every coverage number was always computed against the correct nominal level of 0.77, so no result changed.

## Limitations of this validation

- **Same package versions:** A and B/C used separate environments with identical versions (Python 3.10.22, numpy 1.22.4, scipy 1.13.1, scikit-learn 1.7.2, scanpy 1.9.8, squidpy 1.2.3, anndata 0.10.5.post1, pandas 2.3.3). Bit-identical results are therefore expected, and this does not test robustness across library versions.
- **Narrow scope:** one held-out gene, one dataset (the bundled test data) and one method (SpaGE). Tangram and gimVI were not installed (see `runs/tissue-run2/reports/environment-manager_results.md`), so those methods were not validated.
- **No published numbers to compare against:** the TISSUE README publishes plots but no numeric results for this tutorial. The reference is therefore our direct run of the published code, not values from the paper.

## Reproduce

```bash
# A: direct run, in an environment with TISSUE installed (see the README)
python validation/tissue_direct_run.py --tissue-repo PATH/TO/TISSUE --out validation/direct_run
# compare A with B and C, using the paper2mcp project environment
runs/tissue-run2/TISSUE-env/Scripts/python validation/compare_runs.py \
    --direct validation/direct_run --run runs/tissue-run2 --out validation/comparison
```
