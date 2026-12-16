"""Metrics (SPEC 12, 23.1).

Pages are (doc_id, page) pairs: the gold pages of a question (`Question.gold_pages`, one per
evidence item, duplicates kept) and the retrieved pages of a ranked chunk list, in rank
order (SPEC 12.2). Pairs read from JSON as lists compare as the same pairs.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import islice


def _page(pair: Sequence) -> tuple[str, int]:
    doc_id, page = pair
    return doc_id, page


def page_recall(
    retrieved: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]], k: int
) -> float:
    """The share of evidence items whose page is among the first k retrieved (SPEC 12.2)."""
    if not gold:
        raise ValueError("page recall needs at least one gold page")
    top = {_page(pair) for pair in islice(retrieved, k)}
    return sum(1 for pair in gold if _page(pair) in top) / len(gold)


def reciprocal_rank(
    retrieved: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]], k: int = 10
) -> float:
    """1 / the rank of the first of the first k retrieved that lies on a gold page, or 0
    (SPEC 12.2; its mean over questions is MRR@k)."""
    pages = {_page(pair) for pair in gold}
    for rank, pair in enumerate(islice(retrieved, k), start=1):
        if _page(pair) in pages:
            return 1.0 / rank
    return 0.0


def citation_correct(
    cited: list[int], passage_pages: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]]
) -> bool:
    """True if at least one cited passage lies on a gold page, same document and page
    (SPEC 12.3). Passage i, counted from 1, is `passage_pages[i - 1]`."""
    pages = {_page(pair) for pair in gold}
    for number in cited:
        if not 1 <= number <= len(passage_pages):
            raise ValueError(f"cited passage {number} is not one of {len(passage_pages)}")
        if _page(passage_pages[number - 1]) in pages:
            return True
    return False


def accuracy(labels: list[str]) -> float:
    """correct / the number of rows: every other label or status is not correct (SPEC 12.1)."""
    if not labels:
        raise ValueError("accuracy needs at least one row")
    return sum(1 for label in labels if label == "correct") / len(labels)


def nearest_rank(values: Sequence[float], p: float) -> float:
    """The value at position ceil(p * n / 100), counted from 1, of the sorted values; `p` is
    a percent, 0 < p <= 100 (SPEC 12.4)."""
    if not values:
        raise ValueError("nearest rank needs at least one value")
    if not 0 < p <= 100:
        raise ValueError(f"p is a percent above 0 and at most 100, not {p}")
    ordered = sorted(values)
    return float(ordered[math.ceil(p * len(ordered) / 100) - 1])
