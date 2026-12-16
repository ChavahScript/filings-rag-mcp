"""The backoff helper (SPEC 20, 23, 23.4).

Standard library only (T10.11).
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from datetime import datetime


def utc_now() -> datetime:
    """The default `now` of SPEC 23: the current time, timezone-aware, in UTC."""
    raise NotImplementedError


@dataclass(frozen=True)
class Failure:
    status: int | None
    retry_after: str | None = None
    network: bool = False


class RetryAfterError(RuntimeError):
    """A Retry-After above 300 s (SPEC 23.4, T20.5)."""


def retry_delay(attempt: int, u: float, base: float = 1.0, cap: float = 60.0) -> float:
    raise NotImplementedError


def parse_retry_after(value: str, now: datetime) -> float | None:
    raise NotImplementedError


def is_retryable_status(status: int) -> bool:
    raise NotImplementedError


def http_failure(exc: BaseException) -> Failure:
    raise NotImplementedError


def call_with_backoff(
    fn,
    *,
    max_attempts: int,
    classify,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
):
    raise NotImplementedError


async def acall_with_backoff(
    fn,
    *,
    max_attempts: int,
    classify,
    now=utc_now,
    sleep=asyncio.sleep,
    rand=random.random,
):
    raise NotImplementedError
