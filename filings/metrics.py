"""Metrics (SPEC 12, 23.1)."""

from __future__ import annotations

from collections.abc import Sequence


def page_recall(
    retrieved: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]], k: int
) -> float:
    raise NotImplementedError


def reciprocal_rank(
    retrieved: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]], k: int = 10
) -> float:
    raise NotImplementedError


def citation_correct(
    cited: list[int], passage_pages: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]]
) -> bool:
    raise NotImplementedError


def accuracy(labels: list[str]) -> float:
    raise NotImplementedError


def nearest_rank(values: Sequence[float], p: float) -> float:
    raise NotImplementedError
