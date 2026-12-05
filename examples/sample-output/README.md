# Sample output

`sample-paper.pdf` and `paper-report.md` were produced by a real run of

```bash
project2paper run -p runs/sample --set project=examples/sample-project \
    --set bib=examples/sample-project/refs.bib --set lit_search=off
```

with a small, fast model on every agent. It took about 16 minutes of agent work and used about 8.2
million input tokens (7.3 million of them cached) and 0.27 million output tokens. The agents ran the
project's benchmark themselves; the numbers in the paper are the ones they measured on that machine.
Nothing was edited by hand. A stronger model writes a better paper; the checks are the same.

Literature search was off for this run, so the paper cites only the four references in the sample
project's `refs.bib`. With search on (the default), each literature researcher adds papers found
through OpenAlex and arXiv, and the related-work section must cite a larger share of them.
