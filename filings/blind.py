"""Blind labels by the owner (SPEC 11.3, 23.1)."""

from __future__ import annotations

from pathlib import Path


def draw_sample(
    grades: dict[str, dict[str, tuple[str, str]]], seed: int = 20261216
) -> list[tuple[str, str, str]]:
    raise NotImplementedError


def write_packet(
    sample: list[tuple[str, str, str]],
    answers: dict[tuple[str, str], dict],
    out_dir: Path,
    seed: int = 20261217,
) -> None:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
