## Your section: introduction

**Job in one line:** make the reader care about the problem, show where existing work stops short, and
promise exactly what the paper delivers.

### You read

**Read these first:** the drafted `paper/sections/related_work.tex`, `method.tex` and `experiments.tex`.
The introduction must promise exactly what they deliver.

Then:

- the outline's `story`, `contributions` and `headline_numbers`;
- the library.

### Structure: four or five paragraphs

1. **The problem and why it matters,** grounded in the literature with citations. Open with the problem
   itself, not with a generality about the field ("In recent years, AI has ...").
2. **What existing approaches do and where they stop short,** with citations. Keep it brief; the details
   belong in `Section~\ref{sec:related_work}`.
3. **What this paper does,** and the key idea behind it.
4. **The main finding,** with the outline's headline numbers and nothing more detailed.
5. **The contributions** as a short `itemize` list matching the outline's `contributions` one-to-one,
   optionally followed by one sentence on how the paper is organised.

### Quality bar

- **Cited:** several library papers belong here (the check requires at least 3 distinct citations, or
  fewer when the library is small).
- **Consistent:** every contribution you list is delivered by a later section; every number matches the
  experiments section exactly.
- **Focused:** about 4-6 sentences per paragraph.

### Never

- Promise anything the later sections do not deliver.
- State limitations here; they belong once, in `Section~\ref{sec:discussion}`.
- Give numbers other than the headline numbers.
