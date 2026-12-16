"""TESTING 15 for the runs: the budget stop of the Claude runs (T15.4, T15.5) and the stop
line of the GPU runs (T15.7) (SPEC 10.1, 10.2, 15, 23.1).

The Claude client is a fake that records its calls and returns usage; the vLLM server is
the fake of T10.12. Nothing reaches the network. Every text is synthetic.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import anthropic
import httpx2

from filings.budget import Budget, request_bound_usd
from filings.claude import answer_one, answer_request
from filings.config import load_eval, run_config
from filings.hostrun import run_requests
from filings.run_claude import run_prompts


def read_ledger(path) -> list[dict]:
    """The lines of a ledger in the format of SPEC 15."""
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def empty_ledger(tmp_path, name: str = "spend.jsonl"):
    path = tmp_path / name
    path.write_text("", encoding="utf-8")
    return path


def eval_config(repo_root) -> dict:
    return load_eval(repo_root / "config" / "eval.toml")


def fake_now() -> datetime:
    """The fake now of TESTING (harness): timezone-aware, in UTC."""
    return datetime(2026, 12, 20, 10, 0, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        self.t += 0.5
        return self.t


def recording_async_sleep(calls: list):
    async def sleep(seconds: float) -> None:
        calls.append(seconds)

    return sleep


# --- Raw stream events, with the attributes SPEC 10.2 reads (T10.2's framing) -----------


def message_start(model: str, input_tokens: int) -> SimpleNamespace:
    usage = SimpleNamespace(
        input_tokens=input_tokens,
        output_tokens=0,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=0,
        cache_creation=SimpleNamespace(ephemeral_5m_input_tokens=0, ephemeral_1h_input_tokens=0),
    )
    message = SimpleNamespace(
        id="msg_fake",
        type="message",
        role="assistant",
        model=model,
        content=[],
        stop_reason=None,
        stop_details=None,
        usage=usage,
    )
    return SimpleNamespace(type="message_start", message=message)


def text_block(index: int) -> SimpleNamespace:
    return SimpleNamespace(
        type="content_block_start",
        index=index,
        content_block=SimpleNamespace(type="text", text=""),
    )


def text_delta(index: int, text: str) -> SimpleNamespace:
    return SimpleNamespace(
        type="content_block_delta",
        index=index,
        delta=SimpleNamespace(type="text_delta", text=text),
    )


def block_stop(index: int) -> SimpleNamespace:
    return SimpleNamespace(type="content_block_stop", index=index)


def message_delta(stop_reason: str | None, output_tokens: int) -> SimpleNamespace:
    return SimpleNamespace(
        type="message_delta",
        delta=SimpleNamespace(stop_reason=stop_reason, stop_sequence=None, stop_details=None),
        usage=SimpleNamespace(
            output_tokens=output_tokens,
            input_tokens=None,
            cache_creation_input_tokens=None,
            cache_read_input_tokens=None,
        ),
    )


def message_stop() -> SimpleNamespace:
    return SimpleNamespace(type="message_stop")


def overloaded_529() -> anthropic.APIStatusError:
    request = httpx2.Request("POST", "https://api.anthropic.invalid/v1/messages")
    response = httpx2.Response(529, request=request)
    body = {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}
    return anthropic.APIStatusError("Overloaded", response=response, body=body)


def succeeding_stream(model: str, *, pause: bool = False):
    """Input 100, a text block "Final answer: 1", output 50, then end_turn."""

    async def stream():
        if pause:
            await asyncio.sleep(0)
        yield message_start(model, 100)
        yield text_block(0)
        yield text_delta(0, "Final answer: 1")
        yield block_stop(0)
        yield message_delta("end_turn", 50)
        yield message_stop()

    return stream


def failing_stream(model: str):
    """A message_start with input 100 and a message_delta with output 20, then a 529."""

    async def stream():
        yield message_start(model, 100)
        yield message_delta(None, 20)
        raise overloaded_529()

    return stream


class FakeAsyncClient:
    """`await messages.create(**body, stream=True)` returns the next scripted stream."""

    def __init__(self, streams: list) -> None:
        self.streams = streams
        self.calls: list[dict] = []
        self.messages = SimpleNamespace(create=self.create)

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.streams[len(self.calls) - 1]()


# --- T15.4 -------------------------------------------------------------------------------

HAIKU = "claude-haiku-5-5"
# The keys of the answer rows of SPEC 16, which run_prompts returns exactly (SPEC 23.1).
ANSWER_ROW_KEYS = {
    "id",
    "prompt_sha256",
    "status",
    "reason",
    "attempts",
    "visible_answer",
    "final_answer",
    "citations",
    "bad_citations",
    "declined",
    "flags",
    "stop_reason",
    "refusal_category",
    "model",
    "response_id",
    "input_tokens",
    "output_tokens",
    "cache_write_5m",
    "cache_write_1h",
    "cache_read",
    "ttfa",
    "total",
    "cost_usd",
}


def test_t15_4_the_budget_stops_a_claude_run(tmp_path, repo_root):
    run = run_config(eval_config(repo_root), "haiku-1")
    assert (run["model"], run["effort"], run["max_tokens"]) == (HAIKU, "medium", 16384)
    prompts = [(f"q{i}", f"P{i}") for i in range(1, 6)]
    for _, prompt in prompts:
        body = answer_request(HAIKU, "medium", prompt, 16384)
        assert len(json.dumps(body).encode("utf-8")) == 172
    # (172 + 100) x $0.10 + 16,384 x $0.50 per million.
    assert abs(request_bound_usd(HAIKU, 172, 16384) - 0.0082192) <= 1e-12
    ledger = empty_ledger(tmp_path)
    budget = Budget(limit_usd=0.0287672, ledger=ledger, now=fake_now)  # 3.5 bounds
    client = FakeAsyncClient([succeeding_stream(HAIKU, pause=True)] * 5)

    rows, flags = asyncio.run(
        run_prompts(
            prompts,
            run,
            client,
            budget,
            setting="single",
            clock=FakeClock(),
            now=fake_now,
            sleep=recording_async_sleep([]),
            rand=lambda: 0.5,
        )
    )

    assert len(client.calls) == 3
    assert len(rows) == 5
    for row, (qid, prompt) in zip(rows, prompts, strict=True):
        assert set(row) == ANSWER_ROW_KEYS
        assert row["id"] == qid
        assert row["prompt_sha256"] == hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    assert [row["status"] for row in rows] == ["answered"] * 3 + ["not_run"] * 2
    assert [row["reason"] for row in rows[3:]] == ["budget", "budget"]  # SPEC 15, 23.1
    assert flags == {"budget_stopped": True}
    lines = read_ledger(ledger)
    keys = [f"single/haiku-1/q{i}#1" for i in (1, 2, 3)]
    reserves = [line for line in lines if line["kind"] == "reserve"]
    # The first attempts are reserved in prompt order, each at the bound (SPEC 23.1).
    assert [line["key"] for line in reserves] == keys
    for line in reserves:
        assert abs(line["usd"] - 0.0082192) <= 1e-12
    # Settled in the order the requests end, which SPEC does not fix, each at the cost of
    # its usage at list price: 100 x $0.10 + 50 x $0.50 per million.
    settles = [line for line in lines if line["kind"] == "settle"]
    assert sorted(line["key"] for line in settles) == keys
    for line in settles:
        assert abs(line["usd"] - 0.000035) <= 1e-12
    assert len(lines) == 6


# --- T15.5 -------------------------------------------------------------------------------

SONNET = "claude-sonnet-5-5"
SONNET_BODY = {
    "model": SONNET,
    "max_tokens": 16384,
    "thinking": {"type": "adaptive"},
    "output_config": {"effort": "medium"},
    "messages": [{"role": "user", "content": "P"}],
}
KEY = "single/sonnet/q1"


def run_answer_one(client, budget):
    return asyncio.run(
        answer_one(
            client,
            dict(SONNET_BODY),
            clock=FakeClock(),
            now=fake_now,
            sleep=recording_async_sleep([]),
            rand=lambda: 0.5,
            max_attempts=6,
            budget=budget,
            key=KEY,
            bound_usd=0.01,
        )
    )


def keys_and_kinds(lines: list[dict]) -> list[tuple[str, str]]:
    return [(line["key"], line["kind"]) for line in lines]


def test_t15_5_each_attempt_is_reserved_and_settled(tmp_path):
    ledger = empty_ledger(tmp_path)
    budget = Budget(limit_usd=1, ledger=ledger, now=fake_now)
    client = FakeAsyncClient([failing_stream(SONNET), succeeding_stream(SONNET)])

    result = run_answer_one(client, budget)

    assert len(client.calls) == 2
    assert all(call["stream"] is True for call in client.calls)
    assert result.status == "answered"
    assert result.attempts == 2
    assert [(u.input_tokens, u.output_tokens) for u in result.attempt_usage] == [
        (100, 20),
        (100, 50),
    ]
    # (100 x $2 + 20 x $10) + (100 x $2 + 50 x $10) per million.
    assert abs(result.cost_usd - 0.0011) <= 1e-12
    lines = read_ledger(ledger)
    assert keys_and_kinds(lines) == [
        (f"{KEY}#1", "reserve"),
        (f"{KEY}#1", "settle"),
        (f"{KEY}#2", "reserve"),
        (f"{KEY}#2", "settle"),
    ]
    for line, usd in zip(lines, (0.01, 0.0004, 0.01, 0.0007), strict=True):
        assert abs(line["usd"] - usd) <= 1e-12


def test_t15_5_six_failing_attempts(tmp_path):
    ledger = empty_ledger(tmp_path)
    budget = Budget(limit_usd=1, ledger=ledger, now=fake_now)
    client = FakeAsyncClient([failing_stream(SONNET)] * 6)

    result = run_answer_one(client, budget)

    assert len(client.calls) == 6
    assert result.status == "error"
    assert result.attempts == 6
    lines = read_ledger(ledger)
    attempts = [f"{KEY}#{n}" for n in range(1, 7)]
    assert [line["key"] for line in lines if line["kind"] == "reserve"] == attempts
    settles = [line for line in lines if line["kind"] == "settle"]
    assert [line["key"] for line in settles] == attempts
    for line in settles:
        assert abs(line["usd"] - 0.0004) <= 1e-12
    assert abs(sum(line["usd"] for line in settles) - 0.0024) <= 1e-12


def test_t15_5_the_budget_refuses_the_retry(tmp_path):
    ledger = empty_ledger(tmp_path)
    budget = Budget(limit_usd=0.0101, ledger=ledger, now=fake_now)
    client = FakeAsyncClient([failing_stream(SONNET), succeeding_stream(SONNET)])

    result = run_answer_one(client, budget)

    assert len(client.calls) == 1
    assert (result.status, result.reason, result.attempts) == ("error", "budget", 1)
    assert budget.stopped is True
    lines = read_ledger(ledger)
    assert keys_and_kinds(lines) == [(f"{KEY}#1", "reserve"), (f"{KEY}#1", "settle")]
    assert abs(lines[1]["usd"] - 0.0004) <= 1e-12  # 0.0004 + 0.01 = 0.0104 > 0.0101


# --- T15.7 -------------------------------------------------------------------------------


def content_line(content: str, finish_reason: str | None) -> bytes:
    """A content chunk in the form of SPEC 10.1."""
    chunk = {
        "id": "chatcmpl-1",
        "object": "chat.completion.chunk",
        "created": 1765800000,
        "model": "nemotron-fp8",
        "choices": [
            {
                "index": 0,
                "delta": {"content": content},
                "logprobs": None,
                "finish_reason": finish_reason,
            }
        ],
    }
    return b"data: " + json.dumps(chunk, separators=(",", ":")).encode("utf-8") + b"\n"


def usage_line(prompt_tokens: int, completion_tokens: int) -> bytes:
    """The usage chunk in the form of SPEC 10.1."""
    chunk = {
        "id": "chatcmpl-1",
        "object": "chat.completion.chunk",
        "created": 1765800000,
        "model": "nemotron-fp8",
        "choices": [],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "completion_tokens": completion_tokens,
        },
    }
    return b"data: " + json.dumps(chunk, separators=(",", ":")).encode("utf-8") + b"\n"


DONE = b"data: [DONE]\n"


class SettableClock:
    """Starts at 0; only the fake streams move it (T15.7)."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


class FakeStream:
    """The lines of one completion; it sets the clock before each line it yields."""

    def __init__(self, clock: SettableClock, steps: list[tuple[float, bytes]]) -> None:
        self.clock = clock
        self.steps = list(steps)
        self.read = 0
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self) -> bytes:
        if self.read == len(self.steps):
            raise StopIteration
        t, line = self.steps[self.read]
        self.clock.t = t
        self.read += 1
        return line

    def close(self) -> None:
        self.closed = True


def test_t15_7_the_stop_line(repo_root):
    run = run_config(eval_config(repo_root), "nemotron-off")
    prompts = [(f"q{i}", f"P{i}") for i in range(1, 5)]
    clock = SettableClock()
    complete = [content_line("Final answer: 1", "stop"), usage_line(5000, 5), DONE]
    streams = [
        FakeStream(clock, list(zip((2.0, 3.0, 4.0), complete, strict=True))),
        FakeStream(clock, list(zip((6.0, 7.0, 8.0), complete, strict=True))),
        FakeStream(
            clock,
            [
                (9.0, content_line("Final", None)),
                (11.0, content_line(" answer: 1", None)),
                (12.0, content_line("", "stop")),
                (13.0, usage_line(5000, 5)),
                (14.0, DONE),
            ],
        ),
        FakeStream(clock, list(zip((15.0, 16.0, 17.0), complete, strict=True))),
    ]
    opened_at: list[float] = []

    def get_json(path: str) -> dict:
        assert path == "/v1/models"
        return {"object": "list", "data": [{"id": "nemotron-fp8", "object": "model"}]}

    def post_json(path: str, body: dict) -> dict:
        assert path == "/tokenize"
        return {"count": 5000, "max_model_len": 32768, "tokens": [0] * 5000, "token_strs": None}

    def open_stream(body: dict):
        opened_at.append(clock.t)
        return streams[len(opened_at) - 1]

    def sleep(seconds: float) -> None:
        pass

    rows = run_requests(
        prompts,
        run,
        get_json=get_json,
        post_json=post_json,
        open_stream=open_stream,
        clock=clock,
        now=fake_now,
        sleep=sleep,
        rand=lambda: 0.5,
        stop_at=10.0,
        concurrency=1,
    )

    assert [row["status"] for row in rows] == ["answered", "answered", "not_run", "not_run"]
    assert [row["reason"] for row in rows[2:]] == ["stop_line", "stop_line"]
    assert len(opened_at) == 3
    assert all(t < 10.0 for t in opened_at)
    assert streams[2].closed is True
    assert streams[2].read == 2  # closed after the line at 11
    assert streams[3].read == 0
