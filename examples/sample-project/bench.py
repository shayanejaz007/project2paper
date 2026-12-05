"""Reproducible benchmark: sort-based versus heap-based top-k selection."""
from __future__ import annotations

import argparse
import json
import random
import time

from wordfreq import top_k_heap, top_k_sort


def zipf_text(words: int, vocab: int, seed: int) -> str:
    rng = random.Random(seed)
    weights = [1.0 / rank for rank in range(1, vocab + 1)]
    return " ".join(f"w{i}" for i in rng.choices(range(vocab), weights=weights, k=words))


def best_of(fn, text: str, k: int, repeats: int) -> float:
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter()
        fn(text, k)
        best = min(best, time.perf_counter() - start)
    return best


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--words", type=int, default=200_000)
    ap.add_argument("--vocab", type=int, default=20_000)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    text = zipf_text(a.words, a.vocab, a.seed)
    agree = top_k_sort(text, a.k) == top_k_heap(text, a.k)
    sort_s = best_of(top_k_sort, text, a.k, a.repeats)
    heap_s = best_of(top_k_heap, text, a.k, a.repeats)
    print(json.dumps({"words": a.words, "vocab": a.vocab, "k": a.k, "repeats": a.repeats, "seed": a.seed,
                      "results_agree": agree, "sort_seconds": round(sort_s, 6), "heap_seconds": round(heap_s, 6),
                      "speedup_heap_over_sort": round(sort_s / heap_s, 3)}))


if __name__ == "__main__":
    main()
