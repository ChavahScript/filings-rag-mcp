"""Grading (SPEC 11.1, 11.4, 15, 16, 23.1)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from filings.budget import Budget


@dataclass(frozen=True)
class Grade:
    label: str
    reason: str


def parse_grade(text: str) -> Grade:
    raise NotImplementedError


def custom_id(setting: str, run: str, qid: str, repeat: bool = False) -> str:
    raise NotImplementedError


def grading_order(
    keys: list[tuple[str, str, str]], seed: int = 20261215
) -> list[tuple[str, str, str]]:
    raise NotImplementedError


def grading_groups(
    keys: list[tuple[str, str, str]], seed: int = 20261215
) -> list[list[tuple[str, str, str]]]:
    raise NotImplementedError


@dataclass(frozen=True)
class GradeResult:
    key: tuple[str, str, str]
    label: str
    reason: str | None
    attempts: int
    failures: list[str]
    usage: object


def grade_all(
    client,
    requests: dict[tuple[str, str, str], dict],
    budget: Budget,
    *,
    sleep: Callable[[float], None],
    clock,
    rand,
    repeat: bool = False,
    batch_size: int = 100,
    poll_seconds: float = 60.0,
) -> dict[tuple[str, str, str], GradeResult]:
    raise NotImplementedError


async def grade_live(
    client,
    requests: dict[tuple[str, str, str], dict],
    budget: Budget,
    *,
    clock,
    sleep,
    rand,
    repeat: bool = False,
    concurrency: int = 8,
) -> dict[tuple[str, str, str], GradeResult]:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
