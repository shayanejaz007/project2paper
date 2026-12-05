# Paper report: Label Skew Dominates Algorithm Choice in Split Federated Learning: A Reproducible CIFAR-10 Comparison

## What was produced

- `paper/main.tex` with 7 sections, about 4,856 words
- `paper/refs.bib`: 35 papers in the library, 32 cited
- PDF: built (paper/main.pdf built with tectonic)
- Package: `dist/split-federated-learning-paper.zip`

## What was checked

- Citations: all 32 cited keys resolve to papers returned by OpenAlex/arXiv or supplied in your .bib
- Numbers: 0 unmatched against 1035 recorded evidence values; 0 derived value(s) accepted by the final checker
- Experiments: 11 completed with logs (correctness_tests, dirichlet_sweep_v1, dirichlet_sweep_v2, local_epochs_sensitivity, main_iid_seed1234, main_noniid_seed1234, partition_label_distribution, repeat_iid_seed1, repeat_iid_seed2, repeat_noniid_seed1, repeat_noniid_seed2); 0 planned but not completed; 124 findings in the evidence file
- Independent review: recommendation `weak reject`, scores {"soundness": 2, "clarity": 4, "significance": 2, "originality": 2}
- Final check: passed

## Remaining concerns from the final check

- Headline claim that skew matters more than algorithm choice rests on 15 rounds; the paper states it only at this budget, and a longer budget with an SFL-V1 sweep and several seeds is the open next step
- Dirichlet sweep covers SFL-V2 only, one seed; one of 17 correctness checks (FedAvg bit-exactness) fails from floating-point rounding, as reported

## Claims the evidence does not support (left out or softened)

- Reduced budget (15 rounds, 1 local epoch versus 200 rounds, 5 local epochs in the repository): absolute accuracies are not comparable to the full configuration; no published numbers exist in the repository, so no comparison with them is supported.
- Non-IID final-round accuracies are near 10% chance with strong round-to-round oscillation; rankings among FL, SL, SFL-V1 and SFL-V2 on the repository non-IID split are not established (e.g. SFL-V1 is best at seed 1 but not at others).
- Dirichlet sweep and local-epoch sensitivity are single-seed (1234); the effect of 2 versus 1 local epochs is not shown to be reliable. Each Dirichlet alpha is a single partition draw. No FL or SL runs in the sweep.
- Under IID, SL is about 10 points above the others at 15 rounds; this is a non-converged budget and does not show SL is better at convergence. Wall-clock times are not comparable because the GPU was shared between runs.
- Correctness test 6 (FedAvg of identical models bit-exact) FAILED with max diff 5.96e-08 (float rounding in averaging); this is a tolerance issue, not a logic error shown by the other check (mean of two models exact). Determinism checks used a 1-round run whose accuracy was 10.0%, so they show weight/accuracy reproducibility but not trained-model behaviour.
- Single dataset (CIFAR-10) and single model (ResNet18); no mitigation methods or other cut layers tested; BatchNorm effects not isolated.
- The repository file cifar0.1.txt is a list of 10 index lists, not a dictionary; its README names no source paper.

## Experiments that could not be run

- {"what": "Full 200-round, 5-local-epoch runs and comparison with published numbers", "why": "Exceeds 30 minutes per experiment; the repository contains no published numbers."}
- {"what": "Other datasets or models (e.g. HAM10000, mentioned in script headers)", "why": "Dataset not present; project targets CIFAR-10 ResNet18 only."}
- {"what": "5 local epochs sensitivity point", "why": "Cost is 5x per run; only 1 vs 2 fits the limit."}

## Time and cost

- Time: 7.6 hours of agent work (85 agent attempts)
- Cost: $12.46 reported by the provider (about $9.72 at list prices)
- Tokens: 17,319,733 input (15,648,813 of them cached) and 397,607 output
- Models: claude-code:claude-sonnet-5-5
- With a Claude subscription, Claude Code usage counts against your plan limits instead of being billed per token; the cost above is what Claude Code reported.
- Estimate before the run: 11 minutes to 81 minutes, $4.54 to $17.04

## Before you submit

- Read the whole paper. You are the author and are responsible for every claim.
- Re-run the key experiments yourself and compare with `experiments/runs/*/result.json`.
- Open several cited papers and confirm they say what the text says they say.
- Check the venue's policy on AI assistance and edit the disclosure paragraph to match.
- Replace the author line, add acknowledgements, and apply the venue's template if you have not.
