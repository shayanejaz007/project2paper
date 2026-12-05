# wordfreq

A tiny, dependency-free library for finding the `k` most frequent words in a text, with two
interchangeable selection strategies and a reproducible benchmark.

- `top_k_sort`: count every word, sort all distinct words, take the first `k`. Simple; costs
  `O(n log n)` in the number of distinct words `n`.
- `top_k_heap`: count every word, then select with a bounded heap. Costs `O(n log k)`.

Both return identical results (ties are broken alphabetically), which the tests check.

## Benchmark

```bash
python bench.py --words 200000 --vocab 20000 --k 10 --repeats 5 --seed 7
```

The benchmark draws words from a Zipf-like distribution with a fixed seed, times both strategies
(best of `--repeats`), verifies that they agree, and prints one JSON object.

## Tests

```bash
python -m pytest -q
```

This folder is also the sample input for project2paper's `project2paper` workflow.
