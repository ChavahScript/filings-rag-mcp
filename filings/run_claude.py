"""The Claude runs (SPEC 10.2, 15, 16, 23.1)."""

from __future__ import annotations

import asyncio
import random
import time
from typing import TYPE_CHECKING

from filings.backoff import utc_now

if TYPE_CHECKING:
    from filings.budget import Budget


async def run_prompts(
    prompts: list[tuple[str, str]],
    run: dict,
    client,
    budget: Budget,
    *,
    setting: str,
    clock=time.monotonic,
    now=utc_now,
    sleep=asyncio.sleep,
    rand=random.random,
    concurrency: int = 8,
) -> tuple[list[dict], dict]:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
