"""TESTING section 10: the Nemotron client on the GPU host (SPEC 10.1, 23.1).

The vLLM server is replaced by injected fakes (get_json, post_json, open_stream).
"""

from __future__ import annotations

import copy
import email.message
import hashlib
import itertools
import json
import logging
import os
import stat
import threading
import urllib.error
from datetime import UTC, datetime

import pytest
from testsupport import TESTING, code_blocks, doc_section, exit_status

from filings.config import load_eval, run_config
from filings.hostrun import (
    PreflightError,
    clock_lock,
    main,
    preflight,
    read_stream,
    record_clocks,
    request_body,
    run_requests,
)

# [gpu].clock_fields of SPEC 23.3.
CLOCK_FIELDS = (
    "timestamp,clocks.sm,clocks.max.sm,clocks.applications.graphics,"
    "clocks.default_applications.graphics,clocks.applications.memory,"
    "clocks.default_applications.memory,clocks_event_reasons.active,"
    "clocks_event_reasons.applications_clocks_setting"
)


@pytest.fixture
def at_root(repo_root, monkeypatch):
    """load_eval() reads config/eval.toml relative to the repository root."""
    monkeypatch.chdir(repo_root)
    return repo_root


# --- SSE lines in the forms of SPEC 10.1 -----------------------------------------------


def chunk_line(content: str, finish_reason: str | None = None, model: str = "nemotron-fp8"):
    chunk = {
        "id": "chatcmpl-1",
        "object": "chat.completion.chunk",
        "created": 1765800000,
        "model": model,
        "choices": [
            {
                "index": 0,
                "delta": {"content": content},
                "logprobs": None,
                "finish_reason": finish_reason,
            }
        ],
    }
    return b"data: " + json.dumps(chunk, separators=(",", ":")).encode() + b"\n"


def usage_line(prompt_tokens: int, completion_tokens: int, model: str = "nemotron-fp8"):
    chunk = {
        "id": "chatcmpl-1",
        "object": "chat.completion.chunk",
        "created": 1765800000,
        "model": model,
        "choices": [],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "completion_tokens": completion_tokens,
        },
    }
    return b"data: " + json.dumps(chunk, separators=(",", ":")).encode() + b"\n"


DONE = b"data: [DONE]\n"


def with_empty_lines(lines: list[bytes]) -> list[bytes]:
    """Each event is one data line followed by an empty line (SPEC 10.1)."""
    out: list[bytes] = []
    for line in lines:
        out += [line, b"\n"]
    return out


class TimedClock:
    """Gives the arrival time of each line in turn; read_stream calls it once per line."""

    def __init__(self, times: list[float]):
        self.times = list(times)
        self.calls = 0

    def __call__(self) -> float:
        if self.calls >= len(self.times):
            raise AssertionError("clock() called more often than lines arrived")
        value = self.times[self.calls]
        self.calls += 1
        return value


# --- T10.6 -----------------------------------------------------------------------------


def test_t10_6_request_bodies(at_root):
    """T10.6: the two bodies of SPEC 10.1, from the committed config/eval.toml."""
    cfg = load_eval()
    off = request_body(run_config(cfg, "nemotron-off"), "P")
    on = request_body(run_config(cfg, "nemotron-on"), "P")
    assert off == {
        "model": "nemotron-fp8",
        "messages": [
            {"role": "system", "content": "/no_think"},
            {"role": "user", "content": "P"},
        ],
        "temperature": 0,
        "max_tokens": 2048,
        "seed": 0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    assert "top_p" not in off
    assert on == {
        "model": "nemotron-fp8",
        "messages": [
            {"role": "system", "content": "/think"},
            {"role": "user", "content": "P"},
        ],
        "temperature": 0.6,
        "top_p": 0.95,
        "max_tokens": 16384,
        "seed": 0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }


# --- T10.7 -----------------------------------------------------------------------------


def test_t10_7_read_stream_reasoning_off():
    """T10.7: the first token is the first non-empty content, the first answer token the first
    that adds non-whitespace, and the end the arrival of [DONE], not of the usage chunk; the
    clock is read once per line (SPEC 10.1, Lines and times)."""
    lines = [
        chunk_line(""),
        chunk_line(" "),
        chunk_line("Fi"),
        chunk_line("nal", finish_reason="stop"),
        usage_line(900, 4),
        DONE,
    ]
    clock = TimedClock([1.0, 1.1, 1.2, 1.3, 1.35, 1.4])
    result = read_stream(lines, False, clock=clock)
    assert result.text == " Final"
    assert result.t_first_token == 1.1
    assert result.t_first_answer == 1.2
    assert result.t_end == 1.4
    assert result.finish_reason == "stop"
    assert result.prompt_tokens == 900
    assert result.completion_tokens == 4
    # SPEC 23.1: the distinct model values of the chunks, in order, as a tuple.
    assert result.models == ("nemotron-fp8",)
    assert clock.calls == 6


def test_t10_7_read_stream_reasoning_on():
    """T10.7: the closing tag is found across two deltas; only "Ans" adds non-whitespace.
    The first token, the end and the finish reason follow the rules of the case above."""
    lines = [
        chunk_line("reason"),
        chunk_line("ing</th"),
        chunk_line("ink>"),
        chunk_line("\n"),
        chunk_line("Ans", finish_reason="stop"),
        DONE,
    ]
    clock = TimedClock([1.0, 1.1, 1.2, 1.3, 1.4, 1.5])
    result = read_stream(lines, True, clock=clock)
    assert result.t_first_answer == 1.4
    assert result.text == "reasoning</think>\nAns"
    assert result.t_first_token == 1.0
    assert result.t_end == 1.5
    assert result.finish_reason == "stop"
    assert result.models == ("nemotron-fp8",)
    assert clock.calls == 6


# --- The fake server of T10.12 ---------------------------------------------------------


def complete_stream() -> list[bytes]:
    """T10.12: a content chunk "Final answer: 1" with finish reason stop, a usage chunk with
    5000 and 5, and [DONE], with the empty lines of SPEC 10.1."""
    return with_empty_lines(
        [chunk_line("Final answer: 1", finish_reason="stop"), usage_line(5000, 5), DONE]
    )


class FakeServer:
    def __init__(self, counts, *, models=("nemotron-fp8",), max_model_len=32768, post_error=None):
        self.counts = dict(counts)
        self.models = models
        self.max_model_len = max_model_len
        self.post_error = post_error
        self.streams = [complete_stream]
        self.get_calls: list[str] = []
        self.post_calls: list[tuple[str, dict]] = []
        self.stream_calls: list[dict] = []
        self.raised: list[BaseException] = []  # the errors post_json raised, in order
        self.lock = threading.Lock()

    def get_json(self, path: str) -> dict:
        with self.lock:
            self.get_calls.append(path)
        assert path == "/v1/models"
        return {"object": "list", "data": [{"id": m, "object": "model"} for m in self.models]}

    def post_json(self, path: str, body: dict) -> dict:
        with self.lock:
            self.post_calls.append((path, copy.deepcopy(body)))
        if self.post_error is not None:
            error = self.post_error()
            with self.lock:
                self.raised.append(error)
            raise error
        assert path == "/tokenize"
        prompt = body["messages"][-1]["content"]
        count = self.counts[prompt]
        return {
            "count": count,
            "max_model_len": self.max_model_len,
            "tokens": [0] * count,
            "token_strs": None,
        }

    def open_stream(self, body: dict):
        with self.lock:
            self.stream_calls.append(copy.deepcopy(body))
            make = self.streams[min(len(self.stream_calls), len(self.streams)) - 1]
        return iter(make())


def http_400():
    return urllib.error.HTTPError(
        "http://127.0.0.1:8000/tokenize", 400, "Bad Request", email.message.Message(), None
    )


def counting_clock():
    ticks = itertools.count()
    return lambda: 1000.0 + next(ticks) * 0.01


class Sleeps:
    def __init__(self):
        self.delays: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


def fake_now() -> datetime:
    """A fake now: a fixed, timezone-aware time in UTC (TESTING, No waiting)."""
    return datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


FIRST, SECOND = ("q-alpha", "first synthetic prompt"), ("q-beta", "second synthetic prompt")

# The keys of a line of rows.jsonl (SPEC 16), which run_requests returns as they are (23.1).
ROW_KEYS = {
    "id",
    "prompt_sha256",
    "status",
    "reason",
    "attempts",
    "sent",
    "t_first_token",
    "t_first_answer",
    "t_end",
    "completion",
    "finish_reason",
    "prompt_tokens",
    "completion_tokens",
    "models",
}


def tokenize_body(prompt: str, reasoning: bool) -> dict:
    """The /tokenize body of SPEC 10.1: the run's two chat messages (T9.3's messages)."""
    system = "/think" if reasoning else "/no_think"
    return {
        "model": "nemotron-fp8",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "add_generation_prompt": True,
    }


def _check_tokenize_bodies(server: FakeServer, reasoning: bool) -> None:
    """Every recorded /tokenize body is exactly that of SPEC 10.1 (T10.12)."""
    for path, body in server.post_calls:
        assert path == "/tokenize"
        prompt = body.get("messages", [{}])[-1].get("content")
        assert body == tokenize_body(prompt, reasoning)


def _preflight(server: FakeServer, prompts, run, sleeps=None):
    return preflight(
        prompts,
        run,
        get_json=server.get_json,
        post_json=server.post_json,
        now=fake_now,
        sleep=sleeps if sleeps is not None else Sleeps(),
        rand=lambda: 0.5,
    )


def _run_requests(server: FakeServer, prompts, run, sleeps=None):
    return run_requests(
        prompts,
        run,
        get_json=server.get_json,
        post_json=server.post_json,
        open_stream=server.open_stream,
        clock=counting_clock(),
        now=fake_now,
        sleep=sleeps if sleeps is not None else Sleeps(),
        rand=lambda: 0.5,
    )


# --- T10.12 ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("run_name", "prompts", "counts"),
    [
        ("nemotron-off", [FIRST, SECOND], [5000, 30720]),  # 30,720 + 2,048 = 32,768
        ("nemotron-on", [FIRST], [16384]),  # 16,384 + 16,384 = 32,768
    ],
)
def test_t10_12_preflight_passes(at_root, run_name, prompts, counts):
    """T10.12: prompts that fit pass, through preflight and through run_requests. Each row of
    run_requests has exactly the keys of rows.jsonl, with the values the fake stream gives
    (SPEC 10.1, 16, 23.1)."""
    run = run_config(load_eval(), run_name)
    reasoning = run_name == "nemotron-on"
    table = {prompt: count for (_, prompt), count in zip(prompts, counts, strict=True)}

    server = FakeServer(table)
    assert _preflight(server, prompts, run) == counts
    assert len(server.post_calls) == len(prompts)
    _check_tokenize_bodies(server, reasoning)

    server = FakeServer(table)
    rows = _run_requests(server, prompts, run)
    assert [row["id"] for row in rows] == [qid for qid, _ in prompts]
    for row, (_, prompt) in zip(rows, prompts, strict=True):
        assert set(row) == ROW_KEYS
        assert row["prompt_sha256"] == hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        assert row["status"] == "answered"
        assert row["reason"] is None
        assert row["attempts"] == 1
        assert row["completion"] == "Final answer: 1"
        assert row["finish_reason"] == "stop"
        assert row["prompt_tokens"] == 5000
        assert row["completion_tokens"] == 5
        assert row["models"] == ["nemotron-fp8"]  # a tuple in StreamResult, a list in rows
        for key in ("sent", "t_first_token", "t_end"):
            assert isinstance(row[key], float)
        assert row["sent"] <= row["t_first_token"] <= row["t_end"]
    assert len(server.stream_calls) == len(prompts)
    _check_tokenize_bodies(server, reasoning)


@pytest.mark.parametrize(
    ("run_name", "prompts", "counts", "max_model_len", "failing_id"),
    [
        ("nemotron-off", [FIRST, SECOND], [5000, 30721], 32768, SECOND[0]),
        ("nemotron-on", [FIRST], [16385], 32768, FIRST[0]),
        ("nemotron-off", [FIRST], [5000], 4096, FIRST[0]),
    ],
)
def test_t10_12_preflight_refuses_a_prompt(
    at_root, run_name, prompts, counts, max_model_len, failing_id
):
    """T10.12: a prompt that does not fit, or a server whose max_model_len is not 32,768,
    raises PreflightError naming the first prompt that fails, by its id (SPEC 10.1, 23.1);
    run_requests raises it too and sends no completion."""
    run = run_config(load_eval(), run_name)
    reasoning = run_name == "nemotron-on"
    table = {prompt: count for (_, prompt), count in zip(prompts, counts, strict=True)}

    server = FakeServer(table, max_model_len=max_model_len)
    with pytest.raises(PreflightError) as caught:
        _preflight(server, prompts, run)
    assert failing_id in str(caught.value)
    _check_tokenize_bodies(server, reasoning)

    server = FakeServer(table, max_model_len=max_model_len)
    with pytest.raises(PreflightError) as caught:
        _run_requests(server, prompts, run)
    assert failing_id in str(caught.value)
    assert server.stream_calls == []
    _check_tokenize_bodies(server, reasoning)


def test_t10_12_preflight_wrong_served_model(at_root):
    """T10.12: /v1/models lists only other-model: PreflightError naming /v1/models and the
    models listed (SPEC 10.1), before any /tokenize call; run_requests sends nothing."""
    run = run_config(load_eval(), "nemotron-off")
    table = {FIRST[1]: 5000}

    server = FakeServer(table, models=("other-model",))
    with pytest.raises(PreflightError) as caught:
        _preflight(server, [FIRST], run)
    assert "/v1/models" in str(caught.value)
    assert "other-model" in str(caught.value)
    assert server.post_calls == []

    server = FakeServer(table, models=("other-model",))
    with pytest.raises(PreflightError) as caught:
        _run_requests(server, [FIRST], run)
    assert "/v1/models" in str(caught.value)
    assert "other-model" in str(caught.value)
    assert server.post_calls == []
    assert server.stream_calls == []


def test_t10_12_preflight_http_400(at_root):
    """T10.12: /tokenize answers 400: PreflightError after one attempt, with that HTTPError as
    its __cause__ (SPEC 10.1; 20: a 400 is never retried, so nothing sleeps). It names the
    first prompt that fails (SPEC 10.1, 23.1); run_requests sends no completion."""
    run = run_config(load_eval(), "nemotron-off")
    table = {FIRST[1]: 5000}

    server = FakeServer(table, post_error=http_400)
    sleeps = Sleeps()
    with pytest.raises(PreflightError) as caught:
        _preflight(server, [FIRST], run, sleeps)
    assert len(server.post_calls) == 1
    assert caught.value.__cause__ is server.raised[0]
    assert FIRST[0] in str(caught.value)
    assert sleeps.delays == []
    _check_tokenize_bodies(server, False)

    server = FakeServer(table, post_error=http_400)
    sleeps = Sleeps()
    with pytest.raises(PreflightError) as caught:
        _run_requests(server, [FIRST], run, sleeps)
    assert len(server.post_calls) == 1
    assert caught.value.__cause__ is server.raised[0]
    assert FIRST[0] in str(caught.value)
    assert server.stream_calls == []
    assert sleeps.delays == []


# --- T10.16, run_requests ----------------------------------------------------------------


def test_t10_16_run_requests_model_mismatch(at_root):
    """T10.16: a chunk whose model is not nemotron-fp8 makes the row error, model_mismatch,
    after 1 attempt: it is not retried (SPEC 10.1)."""
    run = run_config(load_eval(), "nemotron-off")
    server = FakeServer({FIRST[1]: 5000})
    server.streams = [
        lambda: with_empty_lines(
            [
                chunk_line("Final"),
                chunk_line(" answer: 1", finish_reason="stop", model="other"),
                usage_line(5000, 5),
                DONE,
            ]
        )
    ]
    rows = _run_requests(server, [FIRST], run)
    assert len(rows) == 1
    assert set(rows[0]) == ROW_KEYS  # every row has the keys of rows.jsonl (SPEC 16, 23.1)
    assert rows[0]["id"] == FIRST[0]
    assert rows[0]["status"] == "error"
    assert rows[0]["reason"] == "model_mismatch"
    assert rows[0]["attempts"] == 1
    assert len(server.stream_calls) == 1


# --- T10.21 ----------------------------------------------------------------------------


def stream_without_done() -> list[bytes]:
    """T10.21: the stream of T10.12 without its `data: [DONE]` line."""
    lines = complete_stream()
    assert lines.count(DONE) == 1
    return [line for line in lines if line != DONE]


def http_500():
    """T10.21: in place of a stream, urllib.error.HTTPError 500, which the fake server's
    open_stream then raises."""
    raise urllib.error.HTTPError(
        "http://127.0.0.1:8000/v1/chat/completions",
        500,
        "Internal Server Error",
        email.message.Message(),
        None,
    )


def backoff_warnings(caplog) -> list[str]:
    """The messages of the WARNING records of the logger filings.backoff, in order."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "filings.backoff" and record.levelno == logging.WARNING
    ]


def _t10_21_run(server: FakeServer) -> tuple[dict, list[dict], list[float]]:
    """run_requests with nemotron-off, one prompt of 5,000 tokens, a clock that always
    returns 0.0, a sleep that records its arguments and rand returning 0.5 (T10.21)."""
    run = run_config(load_eval(), "nemotron-off")
    sleeps = Sleeps()
    rows = run_requests(
        [FIRST],
        run,
        get_json=server.get_json,
        post_json=server.post_json,
        open_stream=server.open_stream,
        clock=lambda: 0.0,
        now=fake_now,
        sleep=sleeps,
        rand=lambda: 0.5,
    )
    return run, rows, sleeps.delays


def test_t10_21_a_stream_that_ends_before_done_is_retried(at_root, caplog):
    """T10.21: a first stream that ends before `data: [DONE]` is a failed attempt, retried as
    a network error (SPEC 10.1, 20); the later streams are complete."""
    caplog.set_level(logging.DEBUG)
    server = FakeServer({FIRST[1]: 5000})
    server.streams = [stream_without_done, complete_stream]
    _, rows, sleeps = _t10_21_run(server)
    assert [row["id"] for row in rows] == [FIRST[0]]
    assert rows[0]["status"] == "answered"
    assert rows[0]["attempts"] == 2
    assert len(server.stream_calls) == 2
    assert sleeps == [0.5]
    assert backoff_warnings(caplog) == ["retry 1 of 2: network error, waiting 0.50 s"]


def test_t10_21_every_stream_ends_before_done(at_root):
    """T10.21: every stream lacks `data: [DONE]`: error, ConnectionError, after the run's
    max_attempts, 3 (SPEC 10.1, 16, 20)."""
    server = FakeServer({FIRST[1]: 5000})
    server.streams = [stream_without_done]
    run, rows, sleeps = _t10_21_run(server)
    assert run["max_attempts"] == 3
    assert [row["id"] for row in rows] == [FIRST[0]]
    assert rows[0]["status"] == "error"
    assert rows[0]["reason"] == "ConnectionError"
    assert rows[0]["attempts"] == run["max_attempts"]
    assert len(server.stream_calls) == 3
    assert sleeps == [0.5, 1.0]


def test_t10_21_http_500_each_time(at_root):
    """T10.21: open_stream raises HTTPError 500 each time: error, "HTTPError 500", after 3
    attempts, with the same sleeps (SPEC 16, 20)."""
    server = FakeServer({FIRST[1]: 5000})
    server.streams = [http_500]
    run, rows, sleeps = _t10_21_run(server)
    assert run["max_attempts"] == 3
    assert [row["id"] for row in rows] == [FIRST[0]]
    assert rows[0]["status"] == "error"
    assert rows[0]["reason"] == "HTTPError 500"
    assert rows[0]["attempts"] == 3
    assert len(server.stream_calls) == 3
    assert sleeps == [0.5, 1.0]


# --- T10.19 ----------------------------------------------------------------------------

BASE_LINE = (
    "2026/12/15 10:00:00.000, 210 MHz, 2040 MHz, 2040 MHz, 2040 MHz, 6251 MHz, 6251 MHz, "
    "0x0000000000000001, Not Active"
)

# The line that driver 620.70.06 printed at M5, its four application-clock values deprecated.
DEPRECATED = "[Requested functionality has been deprecated]"
M5_LINE = (
    f"2026/12/18 06:55:47.602, 210 MHz, 2040 MHz, {DEPRECATED}, {DEPRECATED}, {DEPRECATED}, "
    f"{DEPRECATED}, 0x0000000000000001, Not Active"
)


def clock_header() -> str:
    """The header H of TESTING T10.19, as this host's driver prints it."""
    block = code_blocks(doc_section(TESTING, "10"), "text")[0]
    assert block.startswith("timestamp, clocks.current.sm [MHz], ") and block.count("\n") == 1
    return block.rstrip("\n")


def clock_file(line: str, header: str | None = None) -> str:
    return (header if header is not None else clock_header()) + "\n" + line + "\n"


def _with_value(index: int, value: str) -> str:
    values = BASE_LINE.split(", ")
    values[index] = value
    return ", ".join(values)


def test_t10_19_clock_lock():
    """T10.19: the secondary check for application clocks (SPEC 10.1)."""
    header = clock_header()
    assert clock_lock(clock_file(BASE_LINE)) == []
    assert clock_lock(clock_file(_with_value(3, "810 MHz"))) == ["clocks.applications.graphics"]
    assert clock_lock(clock_file(_with_value(5, "5001 MHz"))) == ["clocks.applications.memory"]
    assert clock_lock(clock_file(_with_value(8, "Active"))) == [
        "clocks_event_reasons.applications_clocks_setting"
    ]
    older = header.replace(
        "clocks_event_reasons.applications_clocks_setting",
        "clocks_throttle_reasons.applications_clocks_setting",
    )
    assert older != header and older.endswith("clocks_throttle_reasons.applications_clocks_setting")
    assert clock_lock(clock_file(_with_value(8, "Active"), header=older)) == [
        "clocks_throttle_reasons.applications_clocks_setting"
    ]


def test_t10_19_clock_lock_on_the_line_of_m5():
    """T10.19: on driver 620.70.06 the deprecated values compare equal, so only the event
    reason can show an -ac setting (SPEC 10.1)."""
    values = M5_LINE.split(", ")
    assert len(values) == 9 and values[3:7] == [DEPRECATED] * 4  # TESTING's premise
    assert clock_lock(clock_file(M5_LINE)) == []
    active = ", ".join(values[:8] + ["Active"])
    assert clock_lock(clock_file(active)) == ["clocks_event_reasons.applications_clocks_setting"]


def test_t10_19_record_clocks(tmp_path):
    """T10.19: record_clocks writes exactly what nvidia-smi printed and returns its clock_lock."""
    for text, expected in [
        (clock_file(_with_value(3, "810 MHz")), ["clocks.applications.graphics"]),
        (clock_file(BASE_LINE), []),
    ]:
        calls: list[list[str]] = []

        def run_cmd(args, text=text, calls=calls):
            calls.append(list(args))
            return text.encode("utf-8")

        path = tmp_path / "clocks.csv"
        assert record_clocks(path, run_cmd=run_cmd, fields=CLOCK_FIELDS) == expected
        assert path.read_bytes() == text.encode("utf-8")
        assert calls == [["nvidia-smi", f"--query-gpu={CLOCK_FIELDS}", "--format=csv"]]


def test_t10_19_clocks_command(at_root, tmp_path, monkeypatch, caplog, capsys):
    """T10.19: hostrun --clocks writes the file; with an application-clock setting it exits
    with 3 after one ERROR record of filings.hostrun naming the field, else with 0 and no
    ERROR record. Nothing goes to stdout (SPEC 23, Messages). nvidia-smi is a fake script on
    PATH that prints a clock file and records its arguments."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    printed = tmp_path / "printed.csv"
    args_file = tmp_path / "args.txt"
    script = bin_dir / "nvidia-smi"
    script.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{args_file}"\ncat "{printed}"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    out = tmp_path / "clocks-before.csv"
    for text, status in [(clock_file(_with_value(3, "810 MHz")), 3), (clock_file(BASE_LINE), 0)]:
        printed.write_text(text)
        caplog.clear()
        capsys.readouterr()
        assert exit_status(main, ["--clocks", str(out)]) == status
        assert out.read_bytes() == text.encode("utf-8")
        assert args_file.read_text().splitlines() == [
            f"--query-gpu={CLOCK_FIELDS}",
            "--format=csv",
        ]
        if status == 3:
            assert [
                record.getMessage()
                for record in caplog.records
                if record.name == "filings.hostrun" and record.levelno == logging.ERROR
            ] == ["application-clock setting found: clocks.applications.graphics"]
        else:
            assert [record for record in caplog.records if record.levelno >= logging.ERROR] == []
        assert capsys.readouterr().out == ""
