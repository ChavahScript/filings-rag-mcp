"""Section 20: the backoff helper (TESTING T20.1 to T20.8; SPEC 20, 23.4).

Every call of the helper gets a fake sleep, rand and now (SPEC 23: time, sleep and jitter),
and the retry lines are read as log records of `filings.backoff` (SPEC 20; SPEC 23: messages).
"""

from __future__ import annotations

import asyncio
import email.message
import logging
import urllib.error
from datetime import UTC, datetime

import anthropic
import httpx2
import pytest

from filings.backoff import (
    Failure,
    RetryAfterError,
    acall_with_backoff,
    call_with_backoff,
    http_failure,
    is_retryable_status,
    parse_retry_after,
    retry_delay,
)
from filings.claude import claude_failure

NOW = datetime(2026, 10, 21, 7, 27, 30, tzinfo=UTC)
REQUEST = httpx2.Request("POST", "http://127.0.0.1/v1/messages")

# T20.7: headers of the 503 that no log record may hold, by name or by value.
PROBE_HEADERS = {"X-Hygiene-Probe": "probe-value-7f3a", "Set-Cookie": "session=cookie-value-91c2"}

# T20.7: the five retry lines of T20.4, exactly as TESTING writes them (SPEC 20).
RETRY_LINES_503 = [
    "retry 1 of 5: status 503, waiting 0.50 s",
    "retry 2 of 5: status 503, waiting 1.00 s",
    "retry 3 of 5: status 503, waiting 2.00 s",
    "retry 4 of 5: status 503, waiting 4.00 s",
    "retry 5 of 5: status 503, waiting 8.00 s",
]


class FakeError(Exception):
    """The error a fake function raises; each instance is told apart by its number."""


def fixed_now() -> datetime:
    return NOW


def half() -> float:
    return 0.5


def http_error(code: int, headers: dict[str, str] | None = None) -> urllib.error.HTTPError:
    """An HTTPError of a server on the loopback, with these headers."""
    message = email.message.Message()
    for name, value in (headers or {}).items():
        message[name] = value
    return urllib.error.HTTPError("http://127.0.0.1:8000/x", code, "status", message, None)


# --- T20.1, T20.2, T20.3 -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("attempt", "u", "delay"),
    [(0, 0.5, 0.5), (1, 0.5, 1.0), (3, 0.25, 2.0), (6, 0.5, 30.0), (9, 0.999, 59.94)],
)
def test_t20_1_retry_delay(attempt, u, delay):
    """T20.1: u × min(cap, base × 2**attempt), tolerance 1e-12 (SPEC 20)."""
    assert abs(retry_delay(attempt, u) - delay) <= 1e-12


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        ("120", 120.0),
        ("1.5", 1.5),
        ("Wed, 21 Oct 2026 07:28:00 GMT", 30.0),
        ("Wed, 21 Oct 2026 07:27:00 GMT", 0.0),
        ("soon", None),
    ],
)
def test_t20_2_parse_retry_after(value, seconds):
    """T20.2: seconds or an HTTP-date, at now = 2026-10-21T07:27:30Z (SPEC 20)."""
    assert parse_retry_after(value, NOW) == seconds


def test_t20_2_an_unreadable_retry_after_uses_the_computed_delay():
    """T20.2: for "soon" the computed delay is used (SPEC 23.4: retry_delay(attempt, rand()))."""
    sleeps: list[float] = []
    calls: list[int] = []

    def fn():
        calls.append(1)
        if len(calls) == 1:
            raise FakeError(1)
        return "done"

    result = call_with_backoff(
        fn,
        max_attempts=6,
        classify=lambda exc: Failure(429, retry_after="soon"),
        sleep=sleeps.append,
        rand=half,
        now=fixed_now,
    )
    assert result == "done"
    assert sleeps == [0.5]


@pytest.mark.parametrize(
    ("status", "retryable"),
    [(s, True) for s in (408, 429, 500, 502, 503, 504, 529)]
    + [(s, False) for s in (400, 401, 403, 404, 413, 422)],
)
def test_t20_3_is_retryable_status(status, retryable):
    """T20.3 (SPEC 20: retried and never-retried statuses)."""
    assert is_retryable_status(status) is retryable


# --- T20.4, T20.5, T20.6 -----------------------------------------------------------------


def always_503():
    """A function that always fails with 503, and the list of the errors it raised."""
    errors: list[FakeError] = []

    def fn():
        errors.append(FakeError(len(errors) + 1))
        raise errors[-1]

    return fn, errors


def test_t20_4_gives_up_after_max_attempts():
    """T20.4: called 6 times, sleeps 0.5 to 8.0, then the last error (SPEC 23.4)."""
    fn, errors = always_503()
    sleeps: list[float] = []
    with pytest.raises(FakeError) as info:
        call_with_backoff(
            fn,
            max_attempts=6,
            classify=lambda exc: Failure(503),
            sleep=sleeps.append,
            rand=half,
            now=fixed_now,
        )
    assert len(errors) == 6
    assert sleeps == [0.5, 1.0, 2.0, 4.0, 8.0]
    assert info.value is errors[-1]


def always_429():
    """A function that always fails with status 429 and Retry-After: 301, and its errors."""
    errors: list[urllib.error.HTTPError] = []

    def fn():
        errors.append(http_error(429, {"Retry-After": "301"}))
        raise errors[-1]

    return fn, errors


def classify_429(exc: BaseException) -> Failure:
    """The Failure of SPEC 23.4's HTTPError row for the 429 of T20.5."""
    return Failure(429, retry_after="301")


def test_t20_5_retry_after_above_300_gives_up_at_once():
    """T20.5: a 429 with Retry-After 301 raises RetryAfterError at once, from the 429, with
    the message of SPEC 20 and no sleep (SPEC 23.4)."""
    fn, errors = always_429()
    sleeps: list[float] = []
    with pytest.raises(RetryAfterError) as info:
        call_with_backoff(
            fn,
            max_attempts=6,
            classify=classify_429,
            sleep=sleeps.append,
            rand=half,
            now=fixed_now,
        )
    assert len(errors) == 1
    assert str(info.value) == "Retry-After of 301 s is above 300 s"
    assert info.value.__cause__ is errors[0]
    assert sleeps == []


def async_always_503():
    errors: list[FakeError] = []

    async def fn():
        errors.append(FakeError(len(errors) + 1))
        raise errors[-1]

    return fn, errors


def async_always_429():
    errors: list[urllib.error.HTTPError] = []

    async def fn():
        errors.append(http_error(429, {"Retry-After": "301"}))
        raise errors[-1]

    return fn, errors


def async_sleeper():
    sleeps: list[float] = []

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    return sleep, sleeps


def test_t20_6_async_gives_up_after_max_attempts():
    """T20.6: T20.4 holds for acall_with_backoff, which awaits fn() and sleep."""
    fn, errors = async_always_503()
    sleep, sleeps = async_sleeper()
    with pytest.raises(FakeError) as info:
        asyncio.run(
            acall_with_backoff(
                fn,
                max_attempts=6,
                classify=lambda exc: Failure(503),
                sleep=sleep,
                rand=half,
                now=fixed_now,
            )
        )
    assert len(errors) == 6
    assert sleeps == [0.5, 1.0, 2.0, 4.0, 8.0]
    assert info.value is errors[-1]


def test_t20_6_async_retry_after_above_300_gives_up_at_once():
    """T20.6: T20.5 holds for acall_with_backoff."""
    fn, errors = async_always_429()
    sleep, sleeps = async_sleeper()
    with pytest.raises(RetryAfterError) as info:
        asyncio.run(
            acall_with_backoff(
                fn,
                max_attempts=6,
                classify=classify_429,
                sleep=sleep,
                rand=half,
                now=fixed_now,
            )
        )
    assert len(errors) == 1
    assert str(info.value) == "Retry-After of 301 s is above 300 s"
    assert info.value.__cause__ is errors[0]
    assert sleeps == []


# --- T20.7 -------------------------------------------------------------------------------


def backoff_warnings(caplog) -> list[str]:
    """The messages of the WARNING records of the logger filings.backoff, in order."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "filings.backoff" and record.levelno == logging.WARNING
    ]


def test_t20_7_the_retry_lines_of_a_503(caplog):
    """T20.7: T20.4, with headers on the 503, logs five exact WARNING lines of
    filings.backoff, and no record holds a header's name or value (SPEC 20)."""
    caplog.set_level(logging.DEBUG)

    def fn():
        raise http_error(503, PROBE_HEADERS)

    with pytest.raises(urllib.error.HTTPError):
        call_with_backoff(
            fn,
            max_attempts=6,
            classify=lambda exc: Failure(503),
            sleep=lambda seconds: None,
            rand=half,
            now=fixed_now,
        )
    assert backoff_warnings(caplog) == RETRY_LINES_503
    texts = [caplog.text, *(record.getMessage() for record in caplog.records)]
    for text in texts:
        for header_text in (*PROBE_HEADERS, *PROBE_HEADERS.values(), "cookie-value-91c2"):
            assert header_text.lower() not in text.lower()


def test_t20_7_a_network_error_is_named(caplog):
    """T20.7: the same with a ConnectionError in place of the 503: the first line is
    `retry 1 of 5: network error, waiting 0.50 s` (SPEC 20)."""
    caplog.set_level(logging.DEBUG)

    def fn():
        raise ConnectionError("connection reset")

    with pytest.raises(ConnectionError):
        call_with_backoff(
            fn,
            max_attempts=6,
            classify=lambda exc: Failure(None, None, True),
            sleep=lambda seconds: None,
            rand=half,
            now=fixed_now,
        )
    assert backoff_warnings(caplog)[:1] == ["retry 1 of 5: network error, waiting 0.50 s"]


# --- T20.8 -------------------------------------------------------------------------------


def status_error(status: int, error_type: str, retry_after: str | None = None):
    """An APIStatusError as anthropic 2.21.0 builds it (SPEC 23.4)."""
    headers = {"retry-after": retry_after} if retry_after is not None else {}
    response = httpx2.Response(status, request=REQUEST, headers=headers)
    body = {"type": "error", "error": {"type": error_type, "message": "made up"}}
    return anthropic.APIStatusError("made up", response=response, body=body)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (http_error(429, {"Retry-After": "7"}), Failure(429, "7")),
        (http_error(404), Failure(404)),
        (ValueError("anything else"), Failure(None)),
    ],
    ids=["http-error-429", "http-error-404", "anything-else"],
)
def test_t20_8_http_failure(exc, expected):
    """T20.8: http_failure on the rows of SPEC 23.4."""
    assert http_failure(exc) == expected


@pytest.mark.parametrize(
    "exc",
    [
        urllib.error.URLError("refused"),
        ConnectionError("reset"),
        TimeoutError("timed out"),
    ],
    ids=["url-error", "connection-error", "timeout-error"],
)
def test_t20_8_http_failure_network(exc):
    """T20.8: URLError, ConnectionError and TimeoutError give Failure(None, None, True)."""
    assert http_failure(exc) == Failure(None, None, True)


@pytest.mark.parametrize(
    "exc",
    [anthropic.APIConnectionError(request=REQUEST), anthropic.APITimeoutError(REQUEST)],
    ids=["api-connection-error", "api-timeout-error"],
)
def test_t20_8_claude_failure_network(exc):
    """T20.8: APIConnectionError, which includes APITimeoutError, gives
    Failure(None, None, True) (SPEC 23.4)."""
    assert claude_failure(exc) == Failure(None, None, True)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (status_error(529, "overloaded_error", "2"), Failure(529, "2")),
        (status_error(400, "invalid_request_error"), Failure(400)),
        (status_error(200, "overloaded_error"), Failure(529)),
        (status_error(200, "api_error"), Failure(500)),
        (status_error(200, "rate_limit_error"), Failure(429)),
        (status_error(200, "timeout_error"), Failure(504)),
        (status_error(200, "invalid_request_error"), Failure(None)),
        (ValueError("anything else"), Failure(None)),
    ],
    ids=[
        "status-529-retry-after",
        "status-400",
        "stream-overloaded",
        "stream-api-error",
        "stream-rate-limit",
        "stream-timeout",
        "stream-invalid-request",
        "anything-else",
    ],
)
def test_t20_8_claude_failure(exc, expected):
    """T20.8: claude_failure on the rows of SPEC 23.4, status 200 typed by the event."""
    assert claude_failure(exc) == expected


@pytest.mark.parametrize(
    ("error_type", "calls_expected"),
    [("invalid_request_error", 1), ("overloaded_error", 6)],
)
def test_t20_8_stream_errors_through_call_with_backoff(error_type, calls_expected):
    """T20.8: invalid_request_error is called once and re-raised; overloaded_error 6 times."""
    exc = status_error(200, error_type)
    calls: list[int] = []

    def fn():
        calls.append(1)
        raise exc

    with pytest.raises(anthropic.APIStatusError) as info:
        call_with_backoff(
            fn,
            max_attempts=6,
            classify=claude_failure,
            sleep=lambda seconds: None,
            rand=half,
            now=fixed_now,
        )
    assert info.value is exc
    assert len(calls) == calls_expected
