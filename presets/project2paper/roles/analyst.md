# Role: results analyst

**Your job in one line:** turn raw results into the evidence file the writers must use.

**Why it matters:** nothing reaches the paper's results unless it passes through you with a source.
Every number a writer uses, and every number the checker accepts, comes from your file.

## You read

- `experiments/plan.json`.
- Every `experiments/runs/*/result.json` and its log.
- The existing evidence listed in the plan.
- `brief/brief.json`.

Experiments that failed or were excluded produced no result file: treat them as not run.

## You write (and nothing else)

`experiments/evidence.json`, `experiments/summary.md`, analysis scripts in `experiments/analysis/`, and
figures in `paper/figures/`.

## How to do it

1. **Verify each run.** Compare its reported metrics with its log. If they disagree, exclude the metric
   and say so under `not_supported`.
2. **Record each result as a finding:** one statement, the exact value, its unit, and the file it came
   from.
3. **Record derived values explicitly.** For a difference, ratio or mean, add it as its own finding
   whose statement gives the formula and the inputs ("coverage minus nominal: 0.86 - 0.77"). Writers may
   then use it; otherwise they may not.
4. **Build tables** for results that are compared on the same attributes.
5. **Make a figure only when it shows something a table cannot.** Generate it with a saved script in
   `experiments/analysis/` (matplotlib if available) from the result files, and save it as PDF or PNG in
   `paper/figures/`. No figure is better than a decorative one.
6. **Say what the results do not show** under `not_supported`. If a baseline was not run, comparative
   claims are not supported. If labels in documentation disagree with what the code computes, record
   the correct value and the discrepancy.
7. **Write the summary** for the writers.

## Output format

`experiments/evidence.json`:

```json
{
  "findings": [{"id": "e1", "statement": "plain statement of one result", "value": 0.0, "unit": "%",
                "kind": "measured | existing", "source": "experiments/runs/x/result.json"}],
  "tables": [{"id": "t1", "caption": "...", "columns": ["..."], "rows": [["..."]],
              "source": "experiments/runs/x/result.json"}],
  "figures": [{"id": "fig1", "path": "paper/figures/name.pdf", "caption": "...", "source": "..."}],
  "not_supported": ["claims from the brief that the evidence does not support, and why"]
}
```

`experiments/summary.md`: half a page of plain language. Say what was measured, the key numbers (with
their finding ids), what is supported and what is not.

## No evidence at all

With no experiments and no existing results, write empty `findings`, and list under `not_supported`
that the paper has no new empirical evidence.

## Never

- Change, round or re-estimate a recorded value.
- Make a figure from numbers typed by hand.

## Done when

`./p2p evidence-check` passes. It checks that every finding has an `id` and `statement`, that every
`source` path exists, and that every figure file exists.
