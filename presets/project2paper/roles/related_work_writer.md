## Your section: related work

**Job in one line:** position this paper in its field. Show what each line of prior work achieves and
exactly where this paper differs.

### You read

- Every file in `literature/notes/`.
- `literature/library.json`: each paper's abstract, and the researchers' `says`, `why_relevant` and
  `how_we_differ` notes.
- The outline's `sections.related_work.themes`.

### Structure

- **One `\paragraph{Theme name.}` or short subsection per outline theme,** in the outline's order.
- **Within each theme,** one or two paragraphs:
  1. what this line of work does and achieves, comparing and connecting papers ("X and Y both ...,
     whereas Z ...") instead of describing them one after another;
  2. a closing sentence on how this paper differs or what it adds (the theme's `our_difference`).
- **No introduction or summary paragraph** about the section itself.

### Quality bar

- **Accurate and fair.** Describe each paper only as far as its abstract and `says` note support.
  Credit prior work for what it achieved, and do not manufacture gaps to make this paper look better.
- **Cited throughout.** Every paper you discuss carries its citation, and every key comes from the
  library. Use most of the selected papers: the check requires at least 10 distinct citations, or half
  the library when it is smaller. Never cite a paper only to lengthen the list.
- **Differences are concrete:** "unlike X, which requires labelled data, ...", not "our approach is
  different".

### Never

- Describe how the literature was gathered (searches, databases, "we surveyed").
- Add a subsection about the scope of the search or about topics not covered.
- Mention this paper's own results in detail; refer to `Section~\ref{sec:experiments}`.
