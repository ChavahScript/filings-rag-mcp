"""Collecting the runs into results/answers/ (SPEC 16, 23.1)."""

from __future__ import annotations

from pathlib import Path

from filings.backoff import utc_now


def check_prompt_hashes(runs: dict[str, dict[str, str]]) -> None:
    raise NotImplementedError


def collect(setting: str, run: str, repo: Path, *, now=utc_now) -> None:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
