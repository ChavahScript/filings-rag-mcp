"""The Claude engine and grader requests (SPEC 10.2, 11.1, 23.1, 23.4)."""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import random
import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anthropic

from filings.backoff import Failure, acall_with_backoff, utc_now
from filings.cost import claude_request_usd

if TYPE_CHECKING:
    from filings.budget import Budget

log = logging.getLogger(__name__)

GRADE_SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "enum": ["correct", "incorrect", "declined"]},
        "reason": {"type": "string"},
    },
    "required": ["label", "reason"],
    "additionalProperties": False,
}

# SPEC 11.1: the grader and its effort.
GRADER_MODEL = "claude-opus-5-5"
GRADER_EFFORT = "high"

# SPEC 23.4: the status of an `error` event in the middle of a stream, which the SDK raises
# with the stream's status, 200, comes from its type. Any other type is not retried.
STREAM_ERROR_STATUS = {
    "overloaded_error": 529,
    "api_error": 500,
    "rate_limit_error": 429,
    "timeout_error": 504,
}


def answer_request(model: str, effort: str, prompt: str, max_tokens: int = 16384) -> dict:
    """The body of an answer (SPEC 10.2): no system prompt, no sampling settings, no
    prefill, `cache_control`, betas, tools or `fallbacks`."""
    return {
        "model": model,
        "max_tokens": max_tokens,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": effort},
        "messages": [{"role": "user", "content": prompt}],
    }


def grader_request(grader_prompt: str, max_tokens: int = 4096) -> dict:
    """The `params` of a grade, which a live grade also sends (SPEC 11.1)."""
    return {
        "model": GRADER_MODEL,
        "max_tokens": max_tokens,
        "thinking": {"type": "adaptive"},
        "output_config": {
            "effort": GRADER_EFFORT,
            "format": {"type": "json_schema", "schema": GRADE_SCHEMA},
        },
        "messages": [{"role": "user", "content": grader_prompt}],
    }


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cache_write_5m: int
    cache_write_1h: int
    cache_read: int


NO_USAGE = Usage(0, 0, 0, 0, 0)


@dataclass(frozen=True)
class ClaudeResult:
    status: str
    reason: str | None
    visible_answer: str | None
    stop_reason: str | None
    refusal_category: str | None
    response_id: str | None
    model: str | None
    usage: Usage
    attempt_usage: list[Usage]
    cost_usd: float
    sent: float | None
    t_first_answer: float | None
    t_end: float | None
    ttfa: float | None
    total: float | None
    truncated: bool
    cache: bool
    attempts: int


def usage_usd(model: str, usage: Usage) -> float:
    """The cost of one attempt's usage at the list price of `model`, the model the request
    named (SPEC 12.6)."""
    return claude_request_usd(
        model,
        usage.input_tokens,
        usage.output_tokens,
        cache_write_5m=usage.cache_write_5m,
        cache_write_1h=usage.cache_write_1h,
        cache_read=usage.cache_read,
    )


def _has_cache(usage: Usage) -> bool:
    return bool(usage.cache_write_5m or usage.cache_write_1h or usage.cache_read)


def _count(value) -> int:
    """A token count of the SDK's usage, which may be None or absent."""
    return int(value or 0)


def stream_usage(events: list[tuple[float, object]]) -> Usage:
    """The usage of a stream, finished or not: that of its last `message_start`, with the
    output tokens of its last `message_delta`, the total so far (SPEC 10.2, 15).

    The cache writes are split by duration as `usage.cache_creation` gives them; without
    that object, every cache-write token is counted at the 5-minute price, the default
    duration. A stream with no `message_start` reported no usage: 0.
    """
    usage = NO_USAGE
    for _, event in events:
        kind = getattr(event, "type", None)
        if kind == "message_start":
            start = event.message.usage
            split = getattr(start, "cache_creation", None)
            if split is None:
                write_5m = _count(getattr(start, "cache_creation_input_tokens", 0))
                write_1h = 0
            else:
                write_5m = _count(getattr(split, "ephemeral_5m_input_tokens", 0))
                write_1h = _count(getattr(split, "ephemeral_1h_input_tokens", 0))
            usage = Usage(
                input_tokens=_count(start.input_tokens),
                output_tokens=_count(getattr(start, "output_tokens", 0)),
                cache_write_5m=write_5m,
                cache_write_1h=write_1h,
                cache_read=_count(getattr(start, "cache_read_input_tokens", 0)),
            )
        elif kind == "message_delta":
            output_tokens = _count(event.usage.output_tokens)
            usage = dataclasses.replace(usage, output_tokens=output_tokens)
    return usage


def _model_matches(requested: str, returned: str | None) -> bool:
    """The requested id, or that id followed by a date, `-YYYYMMDD` (SPEC 10.2, outcome 2)."""
    if returned is None:
        return False
    return re.fullmatch(re.escape(requested) + r"(-[0-9]{8})?", returned) is not None


def consume_stream(events: list[tuple[float, object]], sent: float, model: str) -> ClaudeResult:
    """Applies SPEC 10.2 to one finished stream, each event with its arrival time; the
    result has `attempts` 1. Events of a type not read here are ignored."""
    response_id = None
    response_model = None
    block_types: dict[int, str] = {}
    texts: list[str] = []
    t_first_answer = None
    t_end = None
    stop_reason = None
    stop_details = None
    for arrival, event in events:
        kind = getattr(event, "type", None)
        if kind == "message_start":
            response_id = event.message.id
            response_model = event.message.model
        elif kind == "content_block_start":
            block_types[event.index] = event.content_block.type
        elif kind == "content_block_delta":
            delta = event.delta
            if delta.type == "text_delta" and block_types.get(event.index) == "text":
                texts.append(delta.text)
                # The first answer token: the first text delta after which the visible text
                # so far holds a non-whitespace character.
                if t_first_answer is None and delta.text.strip():
                    t_first_answer = arrival
        elif kind == "message_delta":
            if event.delta.stop_reason is not None:
                stop_reason = event.delta.stop_reason
                stop_details = getattr(event.delta, "stop_details", None)
        elif kind == "message_stop":
            t_end = arrival

    usage = stream_usage(events)
    visible = "".join(texts).strip()
    status, reason, refusal_category = "answered", None, None
    truncated = stop_reason == "max_tokens"
    # The outcomes of SPEC 10.2, in their order; the error after the last attempt (5) is
    # answer_one's.
    if stop_reason == "refusal":
        status = "refused"
        refusal_category = getattr(stop_details, "category", None)
        visible, truncated = "", False
    elif not _model_matches(model, response_model):
        status, reason = "error", "model_mismatch"
        visible, truncated = "", False
    elif not visible:
        status = "no_answer"
    return ClaudeResult(
        status=status,
        reason=reason,
        visible_answer=visible or None,
        stop_reason=stop_reason,
        refusal_category=refusal_category,
        response_id=response_id,
        model=response_model,
        usage=usage,
        attempt_usage=[usage],
        cost_usd=usage_usd(model, usage),
        sent=sent,
        t_first_answer=t_first_answer,
        t_end=t_end,
        ttfa=None if t_first_answer is None else t_first_answer - sent,
        total=None if t_end is None else t_end - sent,
        truncated=truncated,
        cache=_has_cache(usage),
        attempts=1,
    )


class _BudgetRefused(RuntimeError):
    """The budget refused the reservation of an attempt, which is therefore not sent.

    `claude_failure` gives it `Failure(None)`, so the backoff helper re-raises it at once.
    """

    def __init__(self, attempt: int) -> None:
        super().__init__(f"the budget refused attempt {attempt}")
        self.attempt = attempt


def _error_reason(exc: BaseException) -> str:
    """The error's type and status, such as `APIStatusError 529`; a status-200 error event
    has the status of its type (SPEC 23.4), and an error without a status its type alone."""
    status = claude_failure(exc).status
    name = type(exc).__name__
    return name if status is None else f"{name} {status}"


def _unanswered(
    status: str, reason: str, attempt_usage: list[Usage], costs: list[float], sent
) -> ClaudeResult:
    """A result without a stream to read: `not_run`, or `error` after the attempts sent."""
    return ClaudeResult(
        status=status,
        reason=reason,
        visible_answer=None,
        stop_reason=None,
        refusal_category=None,
        response_id=None,
        model=None,
        usage=attempt_usage[-1] if attempt_usage else NO_USAGE,
        attempt_usage=list(attempt_usage),
        cost_usd=float(sum(costs)),
        sent=sent,
        t_first_answer=None,
        t_end=None,
        ttfa=None,
        total=None,
        truncated=False,
        cache=any(_has_cache(usage) for usage in attempt_usage),
        attempts=len(attempt_usage),
    )


async def answer_one(
    client,
    body: dict,
    *,
    clock=time.monotonic,
    now=utc_now,
    sleep=asyncio.sleep,
    rand=random.random,
    max_attempts: int = 6,
    budget: Budget | None = None,
    key: str = "",
    bound_usd: float = 0.0,
) -> ClaudeResult:
    """Sends one request, streamed, and reads it (SPEC 10.2, 15, 23.1).

    Each attempt awaits `client.messages.create(**body, stream=True)` and collects the events,
    through `acall_with_backoff` with `classify=claude_failure`. With a `budget`, attempt n
    is reserved at `bound_usd` under `f"{key}#{n}"` before it is sent, and settled when it
    ends at the cost of the usage it reported, a failed attempt included. If attempt 1 is
    refused, the result is `not_run` with reason `budget` and nothing is sent; if a later one
    is, the result is `error` with reason `budget`. After the last attempt the result is
    `error`. The events of a failed attempt are thrown away, but not its usage.
    """
    model = body["model"]
    attempt_usage: list[Usage] = []
    costs: list[float] = []
    sent_times: list[float] = []
    client_errors: list[BaseException] = []

    def end_attempt(usage: Usage) -> None:
        cost = usage_usd(model, usage)
        attempt_usage.append(usage)
        costs.append(cost)
        if budget is not None:
            budget.settle(f"{key}#{len(attempt_usage)}", cost)

    async def attempt() -> tuple[float, list[tuple[float, object]]]:
        number = len(attempt_usage) + 1
        if budget is not None and not budget.reserve(f"{key}#{number}", bound_usd):
            raise _BudgetRefused(number)
        sent = clock()
        sent_times.append(sent)
        events: list[tuple[float, object]] = []
        try:
            stream = await client.messages.create(**body, stream=True)
            async for event in stream:
                events.append((clock(), event))
        except Exception as exc:
            client_errors.append(exc)
            end_attempt(stream_usage(events))
            raise
        end_attempt(stream_usage(events))
        return sent, events

    try:
        sent, events = await acall_with_backoff(
            attempt,
            max_attempts=max_attempts,
            classify=claude_failure,
            now=now,
            sleep=sleep,
            rand=rand,
        )
    except _BudgetRefused as refused:
        status = "not_run" if refused.attempt == 1 else "error"
        last_sent = sent_times[-1] if sent_times else None
        return _unanswered(status, "budget", attempt_usage, costs, last_sent)
    except Exception as exc:
        # Only an attempt's own failure makes an error row; anything else, such as a ledger
        # that cannot be written, propagates.
        if not any(exc is error or exc.__cause__ is error for error in client_errors):
            raise
        reason = _error_reason(exc)
        log.warning("%s: error %s, attempts sent: %d", key or model, reason, len(attempt_usage))
        return _unanswered("error", reason, attempt_usage, costs, sent_times[-1])

    result = consume_stream(events, sent, model)
    if result.reason == "model_mismatch":
        log.warning("%s: the response's model is %s, not %s", key or model, result.model, model)
    return dataclasses.replace(
        result,
        attempt_usage=list(attempt_usage),
        cost_usd=sum(costs),
        cache=any(_has_cache(usage) for usage in attempt_usage),
        attempts=len(attempt_usage),
    )


def claude_failure(exc: BaseException) -> Failure:
    """The classifier of SPEC 23.4 for the SDK's errors."""
    if isinstance(exc, anthropic.APIConnectionError):  # APITimeoutError included
        return Failure(None, None, True)
    if isinstance(exc, anthropic.APIStatusError):
        if exc.status_code != 200:
            return Failure(exc.status_code, exc.response.headers.get("retry-after"))
        # An `error` event in the middle of a stream: its status comes from its type.
        return Failure(STREAM_ERROR_STATUS.get(exc.type))
    return Failure(None)
