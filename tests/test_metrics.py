"""TESTING section 12: metrics (SPEC 12.1 to 12.4, 23.1). The costs, T12.5, are in test_cost.py.

Pages are (doc_id, page) pairs: the gold pages of SPEC 12.2 (`Question.gold_pages`) and the
retrieved pages of a ranked chunk list, in rank order.
"""

from __future__ import annotations

import pytest

from filings.metrics import accuracy, citation_correct, nearest_rank, page_recall, reciprocal_rank

# T12.1 (SPEC 12.2): page recall@k. Evidence items are counted with their duplicates.
FIRST_GOLD = [("D", 5), ("D", 9)]
FIRST_RETRIEVED = [("D", 3), ("D", 5), ("D", 5), ("D", 7), ("D", 9)]


@pytest.mark.parametrize(
    ("gold", "retrieved", "k", "expected"),
    [
        (FIRST_GOLD, FIRST_RETRIEVED, 1, 0.0),
        (FIRST_GOLD, FIRST_RETRIEVED, 3, 0.5),
        (FIRST_GOLD, FIRST_RETRIEVED, 5, 1.0),
        ([("D", 5), ("D", 5)], [("D", 5)], 1, 1.0),
        ([("D", 5)], [("E", 5)], 1, 0.0),
    ],
    ids=["first-k1", "first-k3", "first-k5", "duplicate-gold", "other-document"],
)
def test_t12_1_page_recall(gold, retrieved, k, expected):
    assert page_recall(retrieved=retrieved, gold=gold, k=k) == expected


def test_t12_2_reciprocal_rank():
    """T12.2 (SPEC 12.2): MRR@10, the mean over questions of 1 / rank, or 0."""
    gold = [("D", 50)]
    at_rank_1 = [("D", 50), ("D", 1), ("D", 2)]
    at_rank_2 = [("D", 1), ("D", 50), ("D", 2)]
    at_rank_11 = [("D", page) for page in range(1, 11)] + [("D", 50)]

    assert reciprocal_rank(retrieved=at_rank_2, gold=gold) == 0.5
    assert reciprocal_rank(retrieved=at_rank_11, gold=gold) == 0.0

    values = [reciprocal_rank(retrieved=r, gold=gold) for r in (at_rank_1, at_rank_2, at_rank_11)]
    assert values == [1.0, 0.5, 0.0]
    assert sum(values) / len(values) == 0.5


# T12.3 (SPEC 12.3): a citation is correct if a cited passage lies on a gold page.
PASSAGE_PAGES = [("D", 3), ("D", 5)]


@pytest.mark.parametrize(
    ("gold", "cited", "expected"),
    [
        ([("D", 5)], [2], True),
        ([("D", 5)], [1], False),
        ([("D", 5)], [], False),
        ([("E", 5)], [2], False),
    ],
    ids=["cites-gold-page", "cites-other-page", "cites-nothing", "same-page-other-document"],
)
def test_t12_3_citation_correct(gold, cited, expected):
    assert citation_correct(cited=cited, passage_pages=PASSAGE_PAGES, gold=gold) is expected


def test_t12_4_nearest_rank():
    """T12.4 (SPEC 12.4, 23.1): `p` is a percent, 0 < p <= 100 (50 for p50); the value at
    position ceil(p * n / 100) of the sorted list."""
    values = [5, 1, 4, 2, 3, 10, 9, 8, 7, 6]
    assert nearest_rank(values, 50) == 5
    assert nearest_rank(values, 90) == 9

    numbers = list(range(1, 151))
    assert nearest_rank(numbers, 50) == 75
    assert nearest_rank(numbers, 90) == 135


def test_t12_6_accuracy():
    """T12.6 (SPEC 12.1): only correct counts as correct."""
    labels = ["correct", "incorrect", "declined", "error", "ungraded", "correct"]
    assert accuracy(labels) == 0.3333333333333333  # 2/6
