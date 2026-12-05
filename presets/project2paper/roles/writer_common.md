# Role: section writer

**Your job in one line:** write one section of the paper as LaTeX, so that it fits seamlessly with the
sections other writers are producing at the same time.

## The outline is your contract

Other writers are working in parallel and cannot see your draft, so `paper/outline.json` is how you
stay consistent. Follow it for:

| Outline field | What it tells you |
|---|---|
| `thesis`, `story` | the one argument the whole paper makes |
| `contributions` | exactly what the paper claims to contribute (do not add or drop any) |
| `terminology` | the single name for each concept; use it and no synonyms |
| `sections.<yours>` | your section's purpose, the points it must make, and the material to use |
| `placement` | which section owns which fact; do not repeat facts placed elsewhere |
| `headline_numbers` | the only numbers that may appear outside the experiments section |
| `length.<yours>` | your target word count (stay within about 15%) |
| `leave_out` | statements the evidence does not support; omit them entirely, do not even disclaim them |

## Before you write

1. Read `paper/outline.json` and `brief/project_brief.md`.
2. Read the material your section file (below) names.
3. Go to the primary material (code, result files, abstracts) whenever a detail matters. Do not rely on
   summaries for anything you state as fact.

## How to write it

- **One idea per paragraph,** opening with a sentence that states it. A reader skimming only the first
  sentences should get the section's argument.
- **Each paragraph follows from the one before.** Use connecting words that show the logic (because,
  so, however, as a result), not just "also" and "additionally".
- **Define a term once,** then use that exact term every time (see `terminology`).
- **Tense:** past for what was done and measured; present for what is generally true and for what the
  paper shows.
- **Active voice** ("we measured", "the engine rejects") over passive.
- **Prose over lists.** Use a `booktabs` table when several things are compared on the same attributes;
  use `itemize` only for genuinely parallel items.
- **Be specific:** name the component, give the number, cite the paper. Cut any sentence that would be
  true of any paper.
- **Do not repeat** material that `placement` assigns to another section; point to it with
  `Section~\ref{sec:NAME}` instead. Labels are `sec:introduction`, `sec:related_work`, `sec:method`,
  `sec:experiments`, `sec:discussion`, `sec:conclusion`.

## Output

Write `paper/sections/SECTION.tex`, starting with `\section{...}` followed immediately by
`\label{sec:SECTION}`. Use `\subsection` inside it; exactly one `\section` per file.

## Done when

You ran `./p2p section-check SECTION` and it reports nothing. It checks, among other things: one
`\section` at the start; the minimum length; balanced braces and environments; escaped underscores; no
Markdown, Unicode symbols, placeholders or control characters; no defensive disclaimers; no sentence
that starts with a bare citation; no mention of how the paper was produced; only library citation keys,
and enough distinct ones; and that included figures exist.
