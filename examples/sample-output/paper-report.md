# Paper report: Heap Versus Sort Selection for Top-k Word Counts: Counting Dominates the Whole Call

## What was produced

- `paper/main.tex` with 7 sections, about 3,435 words
- `paper/refs.bib`: 4 papers in the library, 4 cited
- PDF: built (paper/main.pdf built with latexmk)
- Package: `dist/sample-project-paper.zip`

## What was checked

- Citations: all 4 cited keys resolve to papers returned by OpenAlex/arXiv or supplied in your .bib
- Numbers: 0 unmatched against 138 recorded evidence values; 0 derived value(s) accepted by the final checker
- Experiments: 3 completed with logs (scaling_sweep, seed_variance, phase_split); 0 planned but not completed; 27 findings in the evidence file
- Independent review: recommendation `borderline`, scores {"soundness": 3, "clarity": 3, "significance": 2, "originality": 2}
- Final check: passed

## Remaining concerns from the final check

- Reproducibility: the paper does not say where the code, bench.py and phase_split.py are released, or which script produced each table. The author should add a release location and a table-to-script mapping.
- The V=2000 phase-split differences (under 1 ms) and the single-seed sweep ratios (0.906 to 1.02) are not separated from parity; the paper says so, but a repeated-run phase split at V=2000 is needed to test the claim directly.
- The sweep varies vocabulary (and so distinct-word count), corpus size and k together, so the paper cannot attribute the whole-call speedup to distinct-word count or to counting cost; the paper says so, and a separating experiment would be needed for a stronger claim.
- The comparison omits the standard-library alternatives (Counter.most_common, heapq.nlargest) and the Unix pipeline; the paper states this in the limitations. The author should decide whether to add them before submission.

## Claims the evidence does not support (left out or softened)

- Comparison with natural-language corpora: no such data is in the project or on the machine; all results use the synthetic Zipf workload.
- Comparison with the Unix sort, uniq and head pipeline: not run.
- Comparison with other top-k implementations such as Counter.most_common or heapq.nlargest: not run.
- Tokenisation check (which characters the pattern drops and how many tokens contain an apostrophe): planned but not run; no count is reported.
- The claim that the heap advantage is small or absent at the default sizes: contradicted by the data. The default configuration gives a speedup of 1.267 (e11), and heap is faster on all 10 seeds (e17 to e20).
- The claim that the heap advantage depends on corpus size N: the sweep shows that speedups change with N, but the change is not monotone and each row is a single seed; no trend in N is established.
- The claim that heap selection gives no advantage at vocabulary 2000: speedups there lie between 0.906 and 1.02 on a single seed, which is consistent with parity but does not show it; the phase split shows heap slower only at k=1000, by under 1 ms.
- Asymptotic claims about sort and heap selection: the measured range (N from 50000 to 200000, V from 2000 to 20000) is too small to confirm growth rates.
- Stability of the timing differences across seeds is shown only for the default configuration (seeds 1 to 10); the sweep and phase-split rows each use one seed.
- Variance of the phase split: it is one invocation of best-of-5 timings, so no variance or confidence interval is given for its shares.
- End-to-end timings of the package's top-k functions: they include counting and were noisy at this scale, so they are not used for any claim.
- Any claim about other machines or hardware: all timings come from one shared 2-CPU host, unpinned, and concurrent use of the machine is not excluded.
- Figures: none were produced; the results are fully represented in three tables, so no plot was added.

## Experiments that could not be run

- {"what": "Comparison against real natural-language corpora", "why": "No corpus data is included in the project and none is available on this machine; results are limited to the synthetic Zipf workload."}
- {"what": "Comparison against the Unix sort | uniq | head pipeline", "why": "Not part of the project and would need an external shell pipeline and a separate harness; out of scope for a 4-page workshop paper."}
- {"what": "Multi-machine or hardware-variance study", "why": "Requires more than one machine; only this host is available."}

## Time and cost

- Time: 16 minutes of agent work (32 agent attempts)
- Cost: $0.39 reported by the provider
- Tokens: 8,176,203 input (7,322,579 of them cached) and 268,586 output
- Models: claude-code:claude-haiku-5-5
- With a Claude subscription, Claude Code usage counts against your plan limits instead of being billed per token; the cost above is what Claude Code reported.
- Estimate before the run: 11 minutes to 56 minutes

## Before you submit

- Read the whole paper. You are the author and are responsible for every claim.
- Re-run the key experiments yourself and compare with `experiments/runs/*/result.json`.
- Open several cited papers and confirm they say what the text says they say.
- Check the venue's policy on AI assistance and edit the disclosure paragraph to match.
- Replace the author line, add acknowledgements, and apply the venue's template if you have not.
