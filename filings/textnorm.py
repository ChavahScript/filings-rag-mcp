"""Clean page text and normalisation for comparing texts (SPEC 3.2, 3.3, 23.1)."""

from __future__ import annotations


def clean_page_text(raw: str) -> str:
    raise NotImplementedError


def norm_text(s: str) -> str:
    raise NotImplementedError


def alnum_stream(s: str) -> str:
    raise NotImplementedError


def shingles(s: str) -> set[tuple[str, ...]]:
    raise NotImplementedError


def containment(part: set, whole: set) -> float:
    raise NotImplementedError
