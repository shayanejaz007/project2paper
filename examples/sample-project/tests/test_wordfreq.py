import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wordfreq import count_words, top_k_heap, top_k_sort  # noqa: E402

TEXT = "the cat and the hat and the bat; a cat, a hat"


def test_counts_are_case_insensitive():
    assert count_words("The the THE")["the"] == 3


def test_strategies_agree_and_break_ties_alphabetically():
    assert top_k_sort(TEXT, 3) == top_k_heap(TEXT, 3) == [("the", 3), ("a", 2), ("and", 2)]


def test_k_edge_cases():
    assert top_k_sort(TEXT, 0) == top_k_heap(TEXT, 0) == []
    assert len(top_k_heap(TEXT, 100)) == len(count_words(TEXT))
