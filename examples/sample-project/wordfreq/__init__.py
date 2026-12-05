"""Top-k word frequency with two selection strategies."""
from __future__ import annotations

import heapq
import re
from collections import Counter

__all__ = ["count_words", "top_k_sort", "top_k_heap"]
_WORD = re.compile(r"[a-z0-9']+")


def count_words(text: str) -> Counter:
    """Case-insensitive word counts."""
    return Counter(_WORD.findall(text.lower()))


def top_k_sort(text: str, k: int) -> list[tuple[str, int]]:
    """Sort every distinct word by (-count, word) and keep the first k."""
    if k <= 0:
        return []
    counts = count_words(text)
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:k]


def top_k_heap(text: str, k: int) -> list[tuple[str, int]]:
    """Select the k best with a bounded heap; same order as top_k_sort."""
    if k <= 0:
        return []
    counts = count_words(text)
    return heapq.nsmallest(k, counts.items(), key=lambda kv: (-kv[1], kv[0]))
