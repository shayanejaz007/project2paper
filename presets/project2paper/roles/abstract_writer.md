## Your part: abstract and title

**Job in one line:** summarise the paper that was actually written, in one paragraph, and give it a
precise title.

### You read

All six drafted sections in `paper/sections/`, read completely, and the outline. The abstract
summarises what the sections say, not what the outline hoped.

### You write (and nothing else)

`paper/sections/abstract.tex` and `paper/meta.json`.

### The abstract: one paragraph, 130-200 words, four moves in order

1. **Problem** (one or two sentences): what is hard or unknown, and why it matters.
2. **What this paper does** (one or two sentences): the approach or study, concretely.
3. **Main finding:** the outline's headline numbers, copied exactly as they appear in the experiments
   section.
4. **What it means** for the reader (one sentence).

Mention scope in at most one clause; the abstract is not the place for a list of caveats.

**Format rules (checked):**

- the paragraph text only;
- no `\section`, and no `\begin{abstract}` or `\end{abstract}` (the template adds them);
- no citations, and no abbreviation that is not spelled out;
- at least 80 and at most 300 words, but aim for 130-200.

### The title

Write `paper/meta.json` as `{"title": "...", "keywords": ["..."]}`.

- **Title:** specific and accurate, under 15 words, LaTeX-safe, with no trailing period. A reader should
  know from it what was studied and, if possible, what was found. Avoid "Towards", "A Novel", and
  question titles.
- **Keywords:** 4-6 terms a reader would search for.

### Never

- Mention a result, claim or number that is not in the sections.
- Use hype words or describe how the paper was produced.

### Done when

`./p2p section-check abstract` passes.
