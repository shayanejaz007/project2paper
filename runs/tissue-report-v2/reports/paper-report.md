# Paper report: Reproducing TISSUE Prediction Interval Coverage with an Agent-Built Pipeline: Exact Agreement on plp1

## What was produced

- `paper/main.tex` with 7 sections, about 3,952 words
- `paper/refs.bib`: 34 papers in the library, 27 cited
- PDF: no-latex (LaTeX is not installed; paper/main.tex was written and passed the lint checks)
- Package: `dist/tissue-reproduction-paper.zip`

## What was checked

- Citations: all 27 cited keys resolve to papers returned by OpenAlex/arXiv or supplied in your .bib
- Numbers: 0 unmatched against 62 recorded evidence values; 0 derived value(s) accepted by the final checker
- Experiments: 0 completed with logs (none); 0 planned but not completed; 37 findings in the evidence file
- Independent review: recommendation `weak accept`, scores {"soundness": 3, "clarity": 3, "significance": 2, "originality": 2}
- Final check: passed

## Remaining concerns from the final check

- Coverage is for one gene (plp1), one dataset, one method and one CV seed; the paper states this in Limitations.
- A/B/C agreement uses identical package versions, so it is a wrapper-fidelity check, not a robustness test.
- The run-1 file-ownership violation is the author's account; evidence records only a hash mismatch and a missing wpca.

## Claims the evidence does not support (left out or softened)

- Generalisation of coverage: only one held-out gene (plp1), one dataset (3405 cells) and one method (SpaGE) were run; nothing is shown for other genes or datasets, or for Tangram/gimVI (not installed or validated).
- Coverage above nominal (plp1 0.859912 vs 0.77) is a single-gene observation and does not demonstrate a coverage guarantee in general; calibration-gene mean coverage is 0.7886883615176922.
- Exact A=B=C agreement is expected, not a robustness test: A and B/C used separate environments with identical package versions.
- No published numeric results exist for this tutorial, so no comparison with numbers in the TISSUE paper is possible; the reference is the direct run.
- Run 1 vs run 2 attempts/cost are single runs, not a controlled comparison; no ablation isolates the effect of enforced file ownership.
- Run 1 status lists every stage as succeeded; only the integrity validator flagged the failure, as a SHA-256 mismatch on environment-requirements.txt. The evidence read does not name which later stage changed the file.
- Documentation discrepancy: README says '67% coverage' for alpha 0.23; code computes 1-alpha = 77%, which is what was used.
- Agent-reported mean_pi_width 7.578 is a mean; the validated median width is 7.262453.
- Per-gene and per-cell coverage distributions were not analysed beyond the recorded plp1 and calibration-gene mean.

## Experiments that could not be run

- {"what": "Tangram and gimVI prediction", "why": "Not installed or validated; mode is existing, so no new runs"}
- {"what": "Other genes, datasets or comparison with published numeric results", "why": "No published numbers exist and no new experiments are allowed in existing mode"}

## Time and cost

- Time: 11 minutes of agent work (28 agent attempts)
- Cost: $3.49 reported by the provider (about $2.69 at list prices)
- Tokens: 3,269,922 input (2,744,861 of them cached) and 110,798 output
- Models: claude-code:claude-sonnet-5-5
- With a Claude subscription, Claude Code usage counts against your plan limits instead of being billed per token; the cost above is what Claude Code reported.
- Estimate before the run: 11 minutes to 71 minutes, $4.54 to $17.04

## Before you submit

- Read the whole paper. You are the author and are responsible for every claim.
- Re-run the key experiments yourself and compare with `experiments/runs/*/result.json`.
- Open several cited papers and confirm they say what the text says they say.
- Check the venue's policy on AI assistance and edit the disclosure paragraph to match.
- Replace the author line, add acknowledgements, and apply the venue's template if you have not.
