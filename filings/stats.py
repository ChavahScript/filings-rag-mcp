"""Statistics and the decision rule (SPEC 13, 23.1)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

Z95 = 1.959963984540054


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    raise NotImplementedError


def mcnemar_exact(b: int, c: int) -> float:
    raise NotImplementedError


def paired_bootstrap(
    a: Sequence[int], b: Sequence[int], B: int = 100_000, seed: int = 20261215
) -> tuple[float, float]:
    raise NotImplementedError


def tango_interval(n10: int, n01: int, n: int, z: float = Z95) -> tuple[float, float]:
    raise NotImplementedError


def verdict(
    bootstrap: tuple[float, float], tango: tuple[float, float], margin: float = 10.0
) -> str:
    raise NotImplementedError


def impute(
    rows: Sequence[tuple[str, str | None]], side: str, rule: str = "primary"
) -> tuple[list[int], dict[str, int]]:
    raise NotImplementedError


def failed_run(rows: Sequence[tuple[str, str | None]], max_failed: int = 5) -> bool:
    raise NotImplementedError


def agreement_difference(
    agree_a: int, n_a: int, agree_b: int, n_b: int, z: float = Z95
) -> tuple[float, float, float]:
    raise NotImplementedError


def checker_labels(grader: dict[str, str], checker: dict[str, str]) -> dict[str, str]:
    raise NotImplementedError


@dataclass(frozen=True)
class FinalVerdict:
    verdict: str
    provisional: bool
    disclose: tuple[str, ...]


def final_verdict(
    primary: str,
    favouring_nemotron: str,
    failed: tuple[int, int],
    agreement: tuple[tuple[float, float, float] | None, tuple[float, float, float] | None],
    blind_labels: bool,
    max_failed: int = 5,
    disclose_points: float = 10.0,
) -> FinalVerdict:
    raise NotImplementedError


def cohen_kappa(x: list[str], y: list[str], labels: list[str]) -> float:
    raise NotImplementedError


def flips(x: list[bool], y: list[bool]) -> int:
    raise NotImplementedError
