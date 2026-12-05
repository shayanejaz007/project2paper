# Paper report: Checking TISSUE Prediction-Interval Coverage and Exact Reproduction by an Agent-Built Pipeline

## What was produced

- `paper/main.tex` with 7 sections, about 4,022 words
- `paper/refs.bib`: 46 papers in the library, 20 cited
- PDF: no-latex (LaTeX is not installed; paper/main.tex was written and passed the lint checks)
- Package: `dist/tissue-reproduction-paper.zip`

## What was checked

- Citations: all 20 cited keys resolve to papers returned by OpenAlex/arXiv or supplied in your .bib
- Numbers: 0 unmatched against 47 recorded evidence values; 0 derived value(s) accepted by the final checker
- Experiments: 0 completed with logs (none); 0 planned but not completed; 25 findings in the evidence file
- Independent review: recommendation `weak accept`, scores {"soundness": 3, "clarity": 4, "significance": 2, "originality": 2}
- Final check: passed

## Remaining concerns from the final check

- Only one held-out gene (plp1), one dataset, one method; calibration-gene coverage is in-sample.
- Excess coverage explanation is an untested hypothesis.
- Both environments use identical package versions; no published numeric results to compare against; Tangram/gimVI not validated.

## Claims the evidence does not support (left out or softened)

- TISSUE's coverage behaviour in general: only one gene (plp1), one dataset (bundled test data) and one method (SpaGE) were evaluated; plp1 coverage above nominal is not evidence for other genes or data.
- Coverage at exactly the nominal level: plp1 coverage is above nominal, and the calibration-gene average is only slightly above it. No per-gene breakdown or confidence interval for coverage was recorded.
- Robustness across package versions: A and B/C used identical package versions, so identity is expected and does not test version sensitivity.
- Comparison with published numbers: none exist for this tutorial; the reference is the direct run of the published code.
- Tangram and gimVI predictions: not installed or validated.
- Accuracy of predictions: plp1 prediction is weak (Pearson r 0.309694); the comparison shows agreement between computations, not accuracy.
- Which stage edited the requirements file in run 1: the integrity check records a SHA-256 mismatch on reports/environment-requirements.txt but does not name the stage; attribution rests on the author's account.
- Cost comparison between runs is not controlled; run 2 also included usage-limit pauses and used a different Python version (3.10.22 vs 3.11.17).
- No figure was produced: matplotlib is not available in this environment and tables suffice.

## Experiments that could not be run

- {"what": "Tangram/gimVI prediction validation", "why": "Not installed or validated in the pipeline"}
- {"what": "Comparison with published numeric results", "why": "None available for the bundled data"}
- {"what": "Other genes, datasets, or package-version variation", "why": "Mode existing: no new experiments; study covers one gene, one dataset"}

## Time and cost

- Time: 13 minutes of agent work (29 agent attempts)
- Cost: $3.01 reported by the provider (about $2.34 at list prices)
- Tokens: 2,546,950 input (2,105,265 of them cached) and 102,780 output
- Models: claude-code:claude-sonnet-5-5
- With a Claude subscription, Claude Code usage counts against your plan limits instead of being billed per token; the cost above is what Claude Code reported.
- Estimate before the run: 11 minutes to 71 minutes, $4.54 to $17.04

## Before you submit

- Read the whole paper. You are the author and are responsible for every claim.
- Re-run the key experiments yourself and compare with `experiments/runs/*/result.json`.
- Open several cited papers and confirm they say what the text says they say.
- Check the venue's policy on AI assistance and edit the disclosure paragraph to match.
- Replace the author line, add acknowledgements, and apply the venue's template if you have not.
