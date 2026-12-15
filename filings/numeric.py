"""The numeric checker (SPEC 11.2, 23.1)."""

from __future__ import annotations

from dataclasses import dataclass


def is_number_answer(answer: str) -> bool:
    raise NotImplementedError


@dataclass(frozen=True)
class GoldNumber:
    value: object
    decimals: int
    percent: bool
    negative: bool


def parse_gold(answer: str) -> GoldNumber | None:
    raise NotImplementedError


def question_scale(question: str) -> int:
    raise NotImplementedError


@dataclass(frozen=True)
class CandidateNumber:
    value: object
    percent: bool
    scale_word: object


def candidate_number(final: str) -> CandidateNumber | None:
    raise NotImplementedError


def check(final: str | None, gold: GoldNumber, scale: int) -> str:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
