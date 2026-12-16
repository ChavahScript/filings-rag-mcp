"""Grading (SPEC 11.1, 11.4, 15, 16, 23.1)."""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from filings.backoff import utc_now

if TYPE_CHECKING:
    from filings.budget import Budget
    from filings.claude import Usage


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
    usage: Usage


def grade_all(
    client,
    requests: dict[tuple[str, str, str], dict],
    budget: Budget,
    *,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
    repeat: bool = False,
    batch_size: int = 100,
    poll_seconds: float = 60.0,
    batch_log: Path = Path("results/grades/batches.jsonl"),
) -> dict[tuple[str, str, str], GradeResult]:
    raise NotImplementedError


async def grade_live(
    client,
    requests: dict[tuple[str, str, str], dict],
    budget: Budget,
    *,
    now=utc_now,
    sleep=asyncio.sleep,
    rand=random.random,
    repeat: bool = False,
    concurrency: int = 8,
) -> dict[tuple[str, str, str], GradeResult]:
    raise NotImplementedError


def main(
    argv: list[str] | None = None,
    *,
    client=None,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
