"""The Claude engine and grader requests (SPEC 10.2, 11.1, 23.1, 23.4)."""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from filings.backoff import utc_now

if TYPE_CHECKING:
    from filings.backoff import Failure
    from filings.budget import Budget

GRADE_SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "enum": ["correct", "incorrect", "declined"]},
        "reason": {"type": "string"},
    },
    "required": ["label", "reason"],
    "additionalProperties": False,
}


def answer_request(model: str, effort: str, prompt: str, max_tokens: int = 16384) -> dict:
    raise NotImplementedError


def grader_request(grader_prompt: str, max_tokens: int = 8192) -> dict:
    raise NotImplementedError


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cache_write_5m: int
    cache_write_1h: int
    cache_read: int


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


def consume_stream(events: list[tuple[float, object]], sent: float, model: str) -> ClaudeResult:
    raise NotImplementedError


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
    raise NotImplementedError


def claude_failure(exc: BaseException) -> Failure:
    raise NotImplementedError
