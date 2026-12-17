"""TESTING section 10: the Claude engine (SPEC 10.2, 23.1, 23.4).

The client is always a fake that records its calls; no request leaves the machine.
"""

from __future__ import annotations

import asyncio
import itertools
from datetime import UTC, datetime
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from filings.claude import answer_one, answer_request, consume_stream

HAIKU = "claude-haiku-5-5"

# T10.1: the body of answer_request(HAIKU, "medium", "P") (SPEC 10.2).
HAIKU_BODY = {
    "model": HAIKU,
    "max_tokens": 16384,
    "thinking": {"type": "adaptive"},
    "output_config": {"effort": "medium"},
    "messages": [{"role": "user", "content": "P"}],
}


# --- Fake raw stream events, with the SDK's attribute names (SPEC 10.2, 23.1) ----------


def _event(kind: str, **fields) -> SimpleNamespace:
    return SimpleNamespace(type=kind, **fields)


def message_start(model: str = HAIKU, message_id: str = "msg_1") -> SimpleNamespace:
    usage = SimpleNamespace(
        input_tokens=100,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=0,
        cache_creation=SimpleNamespace(ephemeral_5m_input_tokens=0, ephemeral_1h_input_tokens=0),
    )
    return _event("message_start", message=SimpleNamespace(id=message_id, model=model, usage=usage))


def block_start(index: int, kind: str) -> SimpleNamespace:
    return _event("content_block_start", index=index, content_block=SimpleNamespace(type=kind))


def text_delta(index: int, text: str) -> SimpleNamespace:
    delta = SimpleNamespace(type="text_delta", text=text)
    return _event("content_block_delta", index=index, delta=delta)


def thinking_delta(index: int, thinking: str) -> SimpleNamespace:
    delta = SimpleNamespace(type="thinking_delta", thinking=thinking)
    return _event("content_block_delta", index=index, delta=delta)


def block_stop(index: int) -> SimpleNamespace:
    return _event("content_block_stop", index=index)


def message_delta(stop_reason: str, output_tokens: int, stop_details=None) -> SimpleNamespace:
    return _event(
        "message_delta",
        delta=SimpleNamespace(stop_reason=stop_reason, stop_details=stop_details),
        usage=SimpleNamespace(output_tokens=output_tokens),
    )


def message_stop() -> SimpleNamespace:
    return _event("message_stop")


def t10_2_events(stop_reason: str = "end_turn") -> list[tuple[float, SimpleNamespace]]:
    """The fake raw events of TESTING T10.2, each a (time, event) pair."""
    return [
        (0.4, message_start()),
        (0.5, block_start(0, "thinking")),
        (0.6, thinking_delta(0, "")),
        (1.9, block_stop(0)),
        (1.95, block_start(1, "text")),
        (2.0, text_delta(1, "  ")),
        (2.5, text_delta(1, "Answer")),
        (2.6, block_stop(1)),
        (2.9, message_delta(stop_reason, 50)),
        (3.0, message_stop()),
    ]


def t10_2_cache_events(cache_creation) -> list[tuple[float, SimpleNamespace]]:
    """The events of T10.2 with `cache_creation_input_tokens` 2,000 in `message.usage`, and
    its `cache_creation` as given: None, as the SDK gives a usage without the split by
    duration, or the split."""
    events = t10_2_events()
    start = events[0][1]
    assert start.type == "message_start"
    start.message.usage.cache_creation_input_tokens = 2000
    start.message.usage.cache_creation = cache_creation
    return events


def answer_stream(model: str = HAIKU) -> list[SimpleNamespace]:
    """A complete stream whose visible answer is "Answer"."""
    return [
        message_start(model=model),
        block_start(0, "text"),
        text_delta(0, "Answer"),
        block_stop(0),
        message_delta("end_turn", 50),
        message_stop(),
    ]


# --- A fake AsyncAnthropic client (SPEC 23.1: messages.create returns an async iterable) --


async def _events(items):
    for item in items:
        await asyncio.sleep(0)
        if isinstance(item, BaseException):
            raise item
        yield item


class FakeMessages:
    """Each script is an exception that create raises, or the items of one stream; an
    exception among the items is raised by the stream at that point."""

    def __init__(self, scripts):
        self.scripts = list(scripts)
        self.calls: list[dict] = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        script = self.scripts.pop(0)
        if isinstance(script, BaseException):
            raise script
        return _events(script)


class FakeClient:
    def __init__(self, scripts):
        self.messages = FakeMessages(scripts)


class FakeSleep:
    def __init__(self):
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


def _clock():
    ticks = itertools.count()
    return lambda: next(ticks) * 0.1


def _status_error(status: int, error_type: str, cls=anthropic.APIStatusError):
    """An APIStatusError as anthropic 2.21.0 builds it (SPEC 23.4)."""
    request = httpx2.Request("POST", "https://api.anthropic.invalid/v1/messages")
    response = httpx2.Response(status, request=request)
    body = {"type": "error", "error": {"type": error_type, "message": "synthetic"}}
    return cls(f"synthetic {status}", response=response, body=body)


def _now() -> datetime:
    """A fake now: a fixed, timezone-aware time in UTC (TESTING, No waiting)."""
    return datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _answer_one(client, **kwargs):
    return asyncio.run(
        answer_one(
            client,
            dict(HAIKU_BODY),
            clock=_clock(),
            now=_now,
            sleep=FakeSleep(),
            rand=lambda: 0.5,
            **kwargs,
        )
    )


# --- Tests -----------------------------------------------------------------------------


def test_t10_1_answer_request_body():
    """T10.1: no system, sampling settings, fallbacks, betas, cache_control or tools."""
    assert answer_request(HAIKU, "medium", "P") == HAIKU_BODY


def test_t10_2_consume_stream_times_and_usage():
    """T10.2: the first answer token is the first text delta that adds non-whitespace."""
    result = consume_stream(t10_2_events(), 0.0, HAIKU)
    assert result.status == "answered"
    assert result.ttfa == 2.5
    assert result.total == 3.0
    assert result.visible_answer == "Answer"
    assert result.usage.input_tokens == 100
    assert result.usage.output_tokens == 50
    assert result.refusal_category is None


def _assert_t10_2_answer(result) -> None:
    """What T10.2 gives for its events, whatever their cache tokens."""
    assert result.status == "answered"
    assert result.ttfa == 2.5
    assert result.total == 3.0
    assert result.visible_answer == "Answer"
    assert result.usage.input_tokens == 100
    assert result.usage.output_tokens == 50
    assert result.refusal_category is None


def test_t10_2_cache_writes_without_a_split():
    """T10.2: 2,000 cache-write tokens and `cache_creation` None: every cache-write token at
    the 5-minute price (SPEC 12.6), (100 × $0.10 + 50 × $0.50 + 2,000 × $0.125) per million,
    and the row flagged `cache` (SPEC 10.2, outcome 6)."""
    result = consume_stream(t10_2_cache_events(None), 0.0, HAIKU)
    _assert_t10_2_answer(result)
    assert result.usage.cache_write_5m == 2000
    assert result.usage.cache_write_1h == 0
    assert abs(result.cost_usd - 0.000285) <= 1e-12
    assert result.cache is True


def test_t10_2_cache_writes_split_by_duration():
    """T10.2: the same 2,000 tokens split as 500 for 5 minutes and 1,500 for 1 hour:
    (100 × $0.10 + 50 × $0.50 + 500 × $0.125 + 1,500 × $0.20) per million, flagged `cache`."""
    split = SimpleNamespace(ephemeral_5m_input_tokens=500, ephemeral_1h_input_tokens=1500)
    result = consume_stream(t10_2_cache_events(split), 0.0, HAIKU)
    _assert_t10_2_answer(result)
    assert result.usage.cache_write_5m == 500
    assert result.usage.cache_write_1h == 1500
    assert abs(result.cost_usd - 0.0003975) <= 1e-12
    assert result.cache is True


def test_t10_3_refusal_with_a_category():
    """T10.3: a refusal is refused, with its category, and is not graded (status not
    answered, SPEC 11.1 step 1)."""
    details = SimpleNamespace(type="refusal", category="cyber", explanation=None)
    events = [
        (0.4, message_start()),
        (0.5, message_delta("refusal", 3, stop_details=details)),
        (0.6, message_stop()),
    ]
    result = consume_stream(events, 0.0, HAIKU)
    assert result.status == "refused"
    assert result.refusal_category == "cyber"


def test_t10_4_max_tokens_with_an_answer():
    """T10.4: max_tokens with a visible answer is flagged truncated and graded (answered)."""
    result = consume_stream(t10_2_events(stop_reason="max_tokens"), 0.0, HAIKU)
    assert result.truncated is True
    assert result.status == "answered"


def test_t10_5_retry_after_a_529_mid_stream():
    """T10.5: a 529 after one text delta, then success: 2 attempts, the partial text gone."""
    failing = [message_start(), block_start(0, "text"), text_delta(0, "Partial")]
    failing.append(_status_error(529, "overloaded_error"))
    client = FakeClient([failing, answer_stream()])
    result = _answer_one(client)
    assert result.attempts == 2
    assert result.status == "answered"
    assert result.visible_answer == "Answer"
    assert "Partial" not in result.visible_answer
    assert client.messages.calls == [{**HAIKU_BODY, "stream": True}] * 2


def test_t10_5_retry_after_an_error_event():
    """T10.5: an error event in the stream (status 200, type overloaded_error, SPEC 23.4)."""
    error_event = _status_error(200, "overloaded_error")
    assert error_event.status_code == 200 and error_event.type == "overloaded_error"
    failing = [message_start(), block_start(0, "text"), text_delta(0, "Partial"), error_event]
    client = FakeClient([failing, answer_stream()])
    result = _answer_one(client)
    assert result.attempts == 2
    assert result.status == "answered"
    assert result.visible_answer == "Answer"
    assert "Partial" not in result.visible_answer


def test_t10_5_a_400_is_not_retried():
    """T10.5: a create call that raises a 400: one attempt, outcome error."""
    client = FakeClient([_status_error(400, "invalid_request_error", anthropic.BadRequestError)])
    result = _answer_one(client)
    assert result.attempts == 1
    assert result.status == "error"
    assert len(client.messages.calls) == 1


def test_t10_5_the_reason_of_a_400():
    """T10.5: the 400, raised as anthropic.BadRequestError, as the SDK raises it for that
    status: error after 1 attempt, with the class name, a space and the status (SPEC 16)."""
    client = FakeClient([_status_error(400, "invalid_request_error", anthropic.BadRequestError)])
    result = _answer_one(client)
    assert result.status == "error"
    assert result.attempts == 1
    assert result.reason == "BadRequestError 400"
    assert len(client.messages.calls) == 1


def _overloaded_529():
    """A create call that raises anthropic.OverloadedError on a 529 response, as the SDK
    raises it for that status."""
    return _status_error(529, "overloaded_error", anthropic.OverloadedError)


def _overloaded_event_after_a_text_delta() -> list:
    """A stream that raises the status-200 `overloaded_error` of an `error` event in the
    stream (SPEC 23.4) after one text delta."""
    error_event = _status_error(200, "overloaded_error")
    assert error_event.status_code == 200 and error_event.type == "overloaded_error"
    return [message_start(), block_start(0, "text"), text_delta(0, "Partial"), error_event]


def _connection_error():
    """A create call that raises anthropic.APIConnectionError, which has no status."""
    request = httpx2.Request("POST", "https://api.anthropic.invalid/v1/messages")
    return anthropic.APIConnectionError(request=request)


@pytest.mark.parametrize(
    ("make_script", "reason"),
    [
        (_overloaded_529, "OverloadedError 529"),
        (_overloaded_event_after_a_text_delta, "APIStatusError 529"),
        (_connection_error, "APIConnectionError"),
    ],
    ids=["overloaded-529", "overloaded-error-event", "connection-error"],
)
def test_t10_5_every_attempt_fails(make_script, reason):
    """T10.5: a client whose every attempt fails, with the default 6 attempts: error after
    6, with the class name, then a space and the status when there is one (SPEC 16); the
    status of an error event is that of its type (SPEC 23.4)."""
    client = FakeClient([make_script() for _ in range(6)])
    result = _answer_one(client)
    assert result.status == "error"
    assert result.attempts == 6
    assert len(client.messages.calls) == 6
    assert result.reason == reason


@pytest.mark.parametrize(
    ("model", "status", "reason"),
    [
        ("claude-sonnet-5-5", "error", "model_mismatch"),
        ("claude-haiku-5-5-20261001", "answered", None),
        ("claude-haiku-5-5-latest", "error", "model_mismatch"),
    ],
)
def test_t10_16_answer_one_model_check(model, status, reason):
    """T10.16: only the requested id, or it followed by -YYYYMMDD, is accepted; a mismatch is
    an error after 1 attempt, not retried (SPEC 10.2, outcome 2)."""
    client = FakeClient([answer_stream(model=model), answer_stream(), answer_stream()])
    result = _answer_one(client)
    assert result.status == status
    assert result.attempts == 1
    assert len(client.messages.calls) == 1
    if reason is not None:
        assert result.reason == reason


def test_t10_14_visible_answer_joins_text_blocks():
    """T10.14: the texts of the text blocks joined with "", then stripped."""
    events = [
        (0.4, message_start()),
        (0.5, block_start(0, "text")),
        (0.6, text_delta(0, "  The total")),
        (0.7, text_delta(0, " is 5. ")),
        (0.8, block_stop(0)),
        (0.9, block_start(1, "thinking")),
        (1.0, thinking_delta(1, "not shown")),
        (1.1, block_stop(1)),
        (1.2, block_start(2, "text")),
        (1.3, text_delta(2, "Final answer: 5")),
        (1.4, text_delta(2, "\n")),
        (1.5, block_stop(2)),
        (2.9, message_delta("end_turn", 50)),
        (3.0, message_stop()),
    ]
    result = consume_stream(events, 0.0, HAIKU)
    assert result.visible_answer == "The total is 5. Final answer: 5"


@pytest.mark.parametrize(
    ("stop_details", "category"),
    [
        (SimpleNamespace(type="refusal", category="cyber", explanation=None), "cyber"),
        (None, None),
        (SimpleNamespace(type="refusal", category=None, explanation=None), None),
    ],
)
def test_t10_15_refusal_mid_stream(stop_details, category):
    """T10.15: a refusal after some text keeps no visible answer, and is not graded."""
    events = [
        (0.4, message_start()),
        (0.5, block_start(0, "text")),
        (1.0, text_delta(0, "Partial answer")),
        (1.1, message_delta("refusal", 7, stop_details=stop_details)),
        (1.2, message_stop()),
    ]
    result = consume_stream(events, 0.0, HAIKU)
    assert result.status == "refused"
    assert result.visible_answer is None
    assert result.refusal_category == category


def test_t10_17_thinking_only_then_max_tokens():
    """T10.17: no visible answer and max_tokens: no_answer, truncated, not graded."""
    events = [
        (0.4, message_start()),
        (0.5, block_start(0, "thinking")),
        (0.6, thinking_delta(0, "still thinking")),
        (1.9, block_stop(0)),
        (2.9, message_delta("max_tokens", 16384)),
        (3.0, message_stop()),
    ]
    result = consume_stream(events, 0.0, HAIKU)
    assert result.status == "no_answer"
    assert result.truncated is True
