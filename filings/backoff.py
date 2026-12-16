"""The backoff helper (SPEC 20, 23, 23.4).

Standard library only (T10.11).
"""

from __future__ import annotations

import asyncio
import email.utils
import logging
import random
import re
import time
import urllib.error
from dataclasses import dataclass
from datetime import UTC, datetime

log = logging.getLogger(__name__)

# SPEC 20: the statuses that are retried; every other status is not.
RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504, 529})
# SPEC 20: a Retry-After above this many seconds makes the helper give up at once.
MAX_RETRY_AFTER_S = 300.0

_SECONDS = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def utc_now() -> datetime:
    """The default `now` of SPEC 23: the current time, timezone-aware, in UTC."""
    return datetime.now(UTC)


def utc_text(moment: datetime) -> str:
    """A UTC time as every file writes it, `YYYY-MM-DDTHH:MM:SSZ`, truncated to the second
    (SPEC 23). The time must be timezone-aware."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError(f"a naive datetime has no time zone: {moment!r}")
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class Failure:
    status: int | None
    retry_after: str | None = None
    network: bool = False


class RetryAfterError(RuntimeError):
    """A Retry-After above 300 s (SPEC 23.4, T20.5)."""


def retry_delay(attempt: int, u: float, base: float = 1.0, cap: float = 60.0) -> float:
    """Full jitter: u × min(cap, base × 2**attempt), attempt 0 for the first retry (SPEC 20)."""
    return u * min(cap, base * 2**attempt)


def parse_retry_after(value: str, now: datetime) -> float | None:
    """The seconds a `Retry-After` value asks for, or None when it cannot be read (SPEC 20).

    The value is non-negative seconds, integer or decimal, or an HTTP-date, which gives the
    seconds from `now` until that time, at least 0.
    """
    text = value.strip()
    if _SECONDS.fullmatch(text):
        return float(text)
    try:
        when = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - now).total_seconds())


def is_retryable_status(status: int) -> bool:
    return status in RETRYABLE_STATUSES


def http_failure(exc: BaseException) -> Failure:
    """The classifier for urllib (SPEC 23.4). An HTTPError is a URLError, so it comes first."""
    if isinstance(exc, urllib.error.HTTPError):
        headers = exc.headers
        retry_after = headers.get("Retry-After") if headers is not None else None
        return Failure(exc.code, retry_after)
    if isinstance(exc, urllib.error.URLError | ConnectionError | TimeoutError):
        return Failure(None, None, True)
    return Failure(None)


def _retried(failure: Failure) -> bool:
    return failure.network or (failure.status is not None and is_retryable_status(failure.status))


def _delay(failure: Failure, retry: int, exc: BaseException, now, rand) -> float:
    """The wait before retry number `retry` (0 for the first): the Retry-After when it can
    be read, else the jittered delay (SPEC 23.4)."""
    if failure.retry_after is not None:
        seconds = parse_retry_after(failure.retry_after, now())
        if seconds is not None:
            if seconds > MAX_RETRY_AFTER_S:
                raise RetryAfterError(
                    f"Retry-After of {format(seconds, 'g')} s is above 300 s"
                ) from exc
            return seconds
    return retry_delay(retry, rand())


def _log_retry(retry: int, max_attempts: int, failure: Failure, delay: float) -> None:
    """The WARNING of SPEC 20; it names the status or a network error, never a header."""
    cause = "network error" if failure.network else f"status {failure.status}"
    log.warning("retry %d of %d: %s, waiting %.2f s", retry, max_attempts - 1, cause, delay)


def call_with_backoff(
    fn,
    *,
    max_attempts: int,
    classify,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
):
    """Calls fn() until it returns, retrying what SPEC 20 retries (SPEC 23.4).

    A failure that is not retried re-raises at once; after `max_attempts` attempts the last
    exception is re-raised.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except Exception as exc:
            failure = classify(exc)
            if not _retried(failure) or attempt >= max_attempts:
                raise
            delay = _delay(failure, attempt - 1, exc, now, rand)
            _log_retry(attempt, max_attempts, failure, delay)
            sleep(delay)
    raise ValueError(f"max_attempts must be at least 1, not {max_attempts}")


async def acall_with_backoff(
    fn,
    *,
    max_attempts: int,
    classify,
    now=utc_now,
    sleep=asyncio.sleep,
    rand=random.random,
):
    """The async form of call_with_backoff: it awaits fn() and sleep (SPEC 23.4)."""
    for attempt in range(1, max_attempts + 1):
        try:
            return await fn()
        except Exception as exc:
            failure = classify(exc)
            if not _retried(failure) or attempt >= max_attempts:
                raise
            delay = _delay(failure, attempt - 1, exc, now, rand)
            _log_retry(attempt, max_attempts, failure, delay)
            await sleep(delay)
    raise ValueError(f"max_attempts must be at least 1, not {max_attempts}")
