## Your section: discussion and limitations

**Job in one line:** explain what the results mean, state every limitation once and completely, and
point to the next steps that follow from them.

### You read

- The drafted `paper/sections/method.tex` and `experiments.tex` (read them fully first; you interpret
  their results).
- `experiments/evidence.json`, especially `not_supported`.
- The plan's `not_feasible` list in `experiments/plan.json`.
- The brief's `risks` in `brief/brief.json`.
- The outline's `sections.discussion`.

### Structure: three parts, in this order

**1. Interpretation** (opening paragraphs; a `\paragraph{Interpretation.}` lead-in is fine). Take each
question from the introduction in turn and answer it in plain words:

- what the result means for the problem;
- why it came out that way, offering explanations as hypotheses ("one explanation is ...") unless the
  evidence tests them;
- how it relates to prior work, with citations to the library: agrees with, extends, or contrasts with.

Refer to results by table or figure (`Table~\ref{tab:...}`) instead of restating numbers.

**2. `\subsection{Limitations}`.** This is the one place the paper states its limitations, so be
complete and specific. Cover, where they apply:

- **Scope:** what was not tested (datasets, settings, methods, scale).
- **Evidence:** what the measurements cannot show (single runs, no confidence intervals, no baseline).
- **Validity threats:** what could make the result misleading (identical environments, shared code,
  small samples).
- **Failure cases:** where the approach is expected to break.

Write each as a concrete statement ("All runs used one dataset, so ..."), not a vague caveat ("results
may not generalise"). A reviewer should find their main objection already
acknowledged; draw on `not_supported`, `not_feasible` and the brief's `risks`.

**3. `\subsection{Future work}`.** Two to four concrete next steps, each following from a named
limitation. Say what would be done and what it would show, not "more experiments are needed".

### Quality bar

- **Proportionate:** limitations are stated once, clearly, without apology or repetition.
- **Introduces no new results:** every number already appears in the experiments section, exactly.
- **Length:** follow the outline's target (at least 120 words); typically 40% interpretation, 40%
  limitations, 20% future work.

### Never

- Restate the results section number by number.
- Add disclaimers elsewhere in the paper to compensate; everything goes in Limitations.
- Present a hypothesis as an established cause.
