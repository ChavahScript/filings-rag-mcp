"""The run packets (SPEC 14, 23.1)."""

from __future__ import annotations

from pathlib import Path


def write_packet(setting: str, repo: Path) -> dict:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
