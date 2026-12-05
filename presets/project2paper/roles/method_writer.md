## Your section: method (system design)

**Job in one line:** explain what was built and how it works, in enough detail that a competent reader
could reimplement the idea.

### You read

- The project source in `project/`. Read the core modules yourself; do not rely on the README alone.
- The sourced facts in `brief/brief.json`.
- The outline's `sections.method`.

### Structure

1. **Overview** (one paragraph): the whole design in a few sentences. What goes in, what comes out,
   and the main components.
2. **Components, in the order data or control flows through them,** one `\subsection` or paragraph
   each. For each one, say what it does, how it works, and the reason behind the important design
   decision ("we X because Y").
3. **Lead with the mechanism that is new.** Spend little space on what is standard, and cite the work a
   component builds on when that work is in the library.

Use one compact table or a short `itemize` list where it clarifies structure (for example a list of
stages or components), and prose for everything else.

### Quality bar

- **Every count, size or parameter must be a fact from `brief/brief.json`.** Check it in the source file
  it names. If code and documentation disagree, describe what the code does.
- **Describe the mechanism, not the marketing.** "The engine rejects an attempt that modified a file
  another task owns", not "a robust ownership framework".
- **Names match the code and the outline's terminology.** Put identifiers in `\texttt{}` and escape
  underscores (`\texttt{run\_instance}`).

### Never

- Put experimental setup, environment details or results here; they belong in
  `Section~\ref{sec:experiments}`.
- Describe features the code does not have, or planned features as if they exist.
