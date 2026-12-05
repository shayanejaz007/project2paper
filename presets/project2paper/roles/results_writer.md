## Your section: experiments and results

**Job in one line:** report what was measured, how, and what it shows, so a reader can check every
number and see the pattern at a glance.

### You read

- `experiments/evidence.json`: **the only source of results.**
- `experiments/plan.json` and `experiments/summary.md`.
- The run folders, for setup details (versions, seeds, sizes, commands).

### Structure

1. **Questions** (one short paragraph): the questions the experiments answer, as Q1, Q2 and so on.
2. **`\subsection{Setup}`:**
   - what was run, on what inputs and in what environment;
   - how each metric is computed;
   - what it was compared against.

   If a planned experiment did not run, say so here in one sentence.
3. **One `\subsection` per question.** Open with the finding in one sentence, then give the numbers that
   support it, pointing to the table or figure.
4. **A short closing paragraph or `\subsection{Summary of results}`** on what the results establish.

### Tables and figures

- Reproduce the evidence tables as `booktabs` tables (`\toprule`, `\midrule`, `\bottomrule`). Give each an
  informative caption that says what to notice, and a `\label{tab:...}`.
- Include the listed figures with `\includegraphics[width=0.8\linewidth]{figures/NAME}`, inside a
  `figure` environment with a caption and a `\label{fig:...}`.
- Refer to every table and figure with `Table~\ref{...}` or `Figure~\ref{...}` **before** it appears.
- **Interpret, don't read out.** Say what pattern the numbers show ("coverage exceeds the nominal level
  for every gene"), not every cell again.

### Quality bar

- **Every number exactly as recorded,** including all its decimals. Derived numbers only if they are
  findings in the evidence file.
- **Labels follow the parameters actually run,** not comments in the code (for example, intervals at
  `alpha = 0.23` are 77% intervals).
- **Mixed or negative results are reported as they are.** A clear negative result is a finding.
- **No measurements at all?** Write an honest evaluation from what exists (tests, a worked example) and
  state once that the paper presents no new measurements.

### Never

- Report an experiment without a result file, or a comparison with a baseline that was not run.
- Use "significantly" without a statistical test, or "always" or "state of the art" without evidence.
