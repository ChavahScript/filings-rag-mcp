"""Reading an answer, for all engines (SPEC 10.3, 23.1)."""

from __future__ import annotations


def visible_answer(completion: str, reasoning: bool) -> str | None:
    raise NotImplementedError


def final_answer(text: str) -> str | None:
    raise NotImplementedError


def passage_count(prompt: str) -> int:
    raise NotImplementedError


def citations(text: str, n_passages: int) -> tuple[list[int], int]:
    raise NotImplementedError


def is_declined(final: str | None) -> bool:
    raise NotImplementedError
