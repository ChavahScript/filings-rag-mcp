"""The numbers block of README (SPEC 17, 23.1)."""

from __future__ import annotations

BEGIN = "<!-- results:begin -->"
END = "<!-- results:end -->"


def render_results(summary: dict | None) -> str:
    raise NotImplementedError


def replace_block(text: str, block: str) -> str:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
