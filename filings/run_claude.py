"""The Claude runs (SPEC 10.2, 15, 16, 23.1)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from filings.budget import Budget


async def run_prompts(
    prompts: list[tuple[str, str]],
    run: dict,
    client,
    budget: Budget,
    *,
    setting: str,
    clock,
    sleep,
    rand,
    concurrency: int = 8,
) -> tuple[list[dict], dict]:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
