"""TESTING 11: the grader requests, the grading order and grading (SPEC 11.1, 11.3, 14, 15,
16, 21, 23.1).

The Claude client is a fake that records its calls (TESTING, harness). Its objects are
`types.SimpleNamespace` with the SDK's attribute names (T11.3). Every function under test
gets a fake `sleep`, a fixed `now` and a fixed `rand` (TESTING, "No waiting").

T11.13 and T11.14 run `filings.grade.main` in temporary git repositories made with the
local git command under tmp_path, with no global or system git configuration; nothing is
fetched or pushed. T11.17 runs `filings.blind.main` and `filings.grade.main` in copies of
T11.14's repository. Every question, answer and grade in them is made up for the test, in
the formats of SPEC 1, 16 and 21.
"""

from __future__ import annotations

import ast
import asyncio
import copy
import fcntl
import hashlib
import json
import logging
import os
import random
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pydantic
import pytest
from testsupport import ROOT, exit_status, spec_block

import filings.blind
import filings.grade
from filings.budget import Budget, request_bound_usd
from filings.claude import GRADE_SCHEMA, grader_request
from filings.grade import Grade, grade_all, grade_live, grading_groups, grading_order, parse_grade
from filings.prompt import render_grader_prompt

GRADER_MODEL = "claude-opus-5-5"
VALID_GRADE = '{"label": "correct", "reason": "ok"}'
SCHEMA_FAIL = '{"label": "maybe", "reason": "no"}'

# Usage input 1,000 and output 100 at the batch price of claude-opus-5-5 (SPEC 1: $4 and
# $20 per million tokens, the Message Batches API at 50 %): 1,000 × $2 + 100 × $10 per
# million (T11.3).
SETTLED_BATCH_USD = 0.003

# A fake now: a timezone-aware datetime in UTC (TESTING, "No waiting"), and the form in
# which a file records it (SPEC 23). T11.13 fixes it at 2026-12-20T10:00:00Z.
NOW = datetime(2026, 12, 20, 10, 0, 0, tzinfo=UTC)
NOW_UTC = "2026-12-20T10:00:00Z"

# The four keys of T11.10 and T11.12, and their grading order: group 1 of T11.9.
FOUR_KEYS = [
    ("single", "nemotron-off", "q1"),
    ("single", "haiku-1", "q1"),
    ("single", "nemotron-off", "q2"),
    ("single", "haiku-1", "q2"),
]
FOUR_IN_GRADING_ORDER = [
    ("single", "nemotron-off", "q2"),
    ("single", "haiku-1", "q2"),
    ("single", "haiku-1", "q1"),
    ("single", "nemotron-off", "q1"),
]

# SPEC 16: the keys of a grade row, of an answer row, of every meta (its first table) and
# of the grade command's meta. SPEC 15: the keys of a ledger line.
GRADE_ROW_KEYS = {
    "setting",
    "run",
    "id",
    "custom_id",
    "label",
    "reason",
    "attempts",
    "failures",
    "input_tokens",
    "output_tokens",
    "usd",
}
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
META_KEYS = {
    "command",
    "freeze_commit",
    "head",
    "freeze_sha256",
    "amendments",
    "started_utc",
    "ended_utc",
    "python",
    "packages",
    "machine",
}
GRADE_META_KEYS = META_KEYS | {"budget_usd", "ledger_total_start", "budget_stopped"}
LEDGER_KEYS = {"time", "command", "key", "kind", "usd"}


def spec_grade_schema() -> dict:
    """GRADE_SCHEMA as SPEC 11.1 writes it (its second Python block)."""
    name, _, value = spec_block("11.1", "python", 1).partition("=")
    assert name.strip() == "GRADE_SCHEMA"
    return ast.literal_eval(value.strip())


def cid(key: tuple[str, str, str]) -> str:
    """The custom_id of SPEC 11.1: <setting>__<run>__<id>."""
    return "__".join(key)


def read_jsonl(path: Path) -> list[dict]:
    """The lines of a JSON Lines file: a ledger (SPEC 15), a batch log or grade rows."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def lines_of(ledger: list[dict], key: str, kind: str) -> list[dict]:
    return [line for line in ledger if line["key"] == key and line["kind"] == kind]


def fixed_now(moment: datetime = NOW):
    """A fake now that always returns `moment`."""

    def now() -> datetime:
        return moment

    return now


def request_bytes(params: dict) -> int:
    """SPEC 15: the request bytes, with the default settings of json.dumps."""
    return len(json.dumps(params).encode("utf-8"))


def batch_bound(params: dict) -> float:
    """The bound of a grade at the batch price, as T11.3 writes it (SPEC 15)."""
    return request_bound_usd(GRADER_MODEL, request_bytes(params), 4096, batch=True)


def grade_message(
    text: str = VALID_GRADE,
    *,
    stop_reason: str = "end_turn",
    model: str = GRADER_MODEL,
    input_tokens: int = 1000,
    output_tokens: int = 100,
) -> SimpleNamespace:
    return SimpleNamespace(
        id="msg_fake",
        type="message",
        role="assistant",
        model=model,
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        ),
    )


def succeeded(text: str = VALID_GRADE, **kwargs) -> SimpleNamespace:
    return SimpleNamespace(type="succeeded", message=grade_message(text, **kwargs))


def errored() -> SimpleNamespace:
    error = SimpleNamespace(type="api_error", message="fake")
    return SimpleNamespace(type="errored", error=SimpleNamespace(type="error", error=error))


def expired() -> SimpleNamespace:
    return SimpleNamespace(type="expired")


class FakeBatches:
    """messages.batches of T11.3: create, retrieve and results.

    `script[custom_id]` gives the result of each batch that the custom_id is sent in, in
    order; a custom_id that the script does not name gets `succeeded()` with a valid grade
    and usage 1,000 and 100, every time. Every call goes into `events`, with a copy of the
    ledger at each create; `batches` keeps the requests of each batch, in creation order.
    """

    def __init__(self, events: list, ledger: Path, script: dict[str, list] | None = None):
        self.events = events
        self.ledger = ledger
        self.script = script or {}
        self.sent: dict[str, int] = {}
        self.batches: dict[str, list[dict]] = {}
        self.entries: dict[str, list] = {}
        self.polls: dict[str, int] = {}

    def create(self, *, requests, **kwargs):
        batch_id = f"batch_{len(self.batches) + 1}"
        requests = copy.deepcopy(list(requests))
        entries = []
        for request in requests:
            custom_id = request["custom_id"]
            n = self.sent.get(custom_id, 0)
            self.sent[custom_id] = n + 1
            script = self.script.get(custom_id)
            result = succeeded() if script is None else script[n]
            entries.append(SimpleNamespace(custom_id=custom_id, result=result))
        self.batches[batch_id] = requests
        self.entries[batch_id] = entries
        self.events.append(
            ("create", batch_id, [r["custom_id"] for r in requests], read_jsonl(self.ledger))
        )
        return SimpleNamespace(id=batch_id, processing_status="in_progress")

    def retrieve(self, batch_id, **kwargs):
        n = self.polls.get(batch_id, 0)
        self.polls[batch_id] = n + 1
        status = "in_progress" if n == 0 else "ended"
        self.events.append(("retrieve", batch_id, status))
        return SimpleNamespace(id=batch_id, processing_status=status)

    def results(self, batch_id, **kwargs):
        self.events.append(("results", batch_id))
        yield from self.entries[batch_id]


def fake_batch_client(
    events: list, ledger: Path, script: dict[str, list] | None = None
) -> SimpleNamespace:
    return SimpleNamespace(messages=SimpleNamespace(batches=FakeBatches(events, ledger, script)))


def recording_sleep(events: list):
    def sleep(seconds: float) -> None:
        events.append(("sleep", seconds))

    return sleep


def creates(events: list) -> list[tuple[int, tuple]]:
    return [(i, event) for i, event in enumerate(events) if event[0] == "create"]


# --- T11.1, T11.2 ----------------------------------------------------------------------


def test_t11_1_grade_schema_is_the_block_of_spec_11_1():
    assert spec_grade_schema() == GRADE_SCHEMA


def test_t11_1_grader_request():
    assert grader_request("G") == {
        "model": "claude-opus-5-5",
        "max_tokens": 4096,  # set from the development runs (SPEC 11.1)
        "thinking": {"type": "adaptive"},
        "output_config": {
            "effort": "high",
            "format": {"type": "json_schema", "schema": spec_grade_schema()},
        },
        "messages": [{"role": "user", "content": "G"}],
    }


def test_t11_2_parse_grade_accepts_a_valid_grade():
    assert parse_grade('{"label": "correct", "reason": "ok"}') == Grade("correct", "ok")


@pytest.mark.parametrize(
    "text",
    [
        '{"label": "maybe", "reason": ""}',
        '{"label": "correct"}',
        '{"label": "correct", "reason": "ok", "extra": "x"}',
        "not json",
    ],
)
def test_t11_2_parse_grade_rejects_what_fails_the_schema(text):
    with pytest.raises(pydantic.ValidationError):
        parse_grade(text)


# --- T11.4, T11.9: order and groups ------------------------------------------------------


def test_t11_4_grading_order():
    shuffled = list(range(10))
    random.Random(20261215).shuffle(shuffled)
    assert shuffled == [8, 0, 3, 6, 9, 4, 2, 7, 1, 5]  # TESTING's premise

    keys = [("s", "r", f"q{i}") for i in range(10)]
    expected = [("s", "r", f"q{i}") for i in (8, 0, 3, 6, 9, 4, 2, 7, 1, 5)]
    assert grading_order(keys) == expected
    assert grading_order(list(reversed(keys))) == expected  # sorted before the shuffle


def test_t11_9_grading_groups():
    keys = [
        ("single", "nemotron-off", "q1"),
        ("single", "haiku-1", "q1"),
        ("single", "nemotron-off", "q2"),
        ("single", "haiku-1", "q2"),
        ("single", "sonnet", "q1"),
        ("shared", "haiku", "q1"),
    ]
    groups = grading_groups(keys)
    assert [list(group) for group in groups] == [
        FOUR_IN_GRADING_ORDER,
        [("shared", "haiku", "q1"), ("single", "sonnet", "q1")],
    ]


# --- T11.3: grading through the fake batch client ---------------------------------------


def test_t11_3_grading_through_the_fake_batch_client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # anything written to a relative path stays here
    ledger = tmp_path / "spend.jsonl"  # missing until its first line (SPEC 15)
    batch_log = tmp_path / "grades" / "batches.jsonl"
    runs = {"a": "nemotron-off", "b": "nemotron-off", "c": "nemotron-off"}
    runs |= {"d": "haiku-1", "e": "haiku-1", "f": "haiku-1"}
    keys = {q: ("single", run, q) for q, run in runs.items()}  # group 1
    keys["g"] = ("shared", "haiku", "g")  # group 2 (SPEC 11.1, step 2)
    prompts = {q: f"Grader prompt {q}." for q in keys}
    requests = {keys[q]: grader_request(prompts[q]) for q in keys}
    for params in requests.values():
        assert request_bytes(params) == 432  # TESTING's premise
    ids = {q: cid(keys[q]) for q in keys}
    script = {
        ids["a"]: [succeeded()],
        ids["b"]: [succeeded(stop_reason="refusal"), succeeded()],
        ids["c"]: [succeeded(SCHEMA_FAIL), succeeded(SCHEMA_FAIL)],
        ids["d"]: [succeeded(stop_reason="max_tokens"), succeeded()],
        ids["e"]: [errored(), expired()],
        ids["f"]: [succeeded(model="claude-sonnet-5-5"), succeeded()],
        ids["g"]: [succeeded()],
    }
    events: list = []
    client = fake_batch_client(events, ledger, script)
    budget = Budget(limit_usd=10, ledger=ledger, now=fixed_now())

    results = grade_all(
        client,
        requests,
        budget,
        now=fixed_now(),
        sleep=recording_sleep(events),
        rand=lambda: 0.5,
        batch_log=batch_log,
    )

    # The outcomes; failures as the grade rows of SPEC 16 name them; usage summed over the
    # attempts, 0 for an attempt that reported none (SPEC 23.1).
    expected = {
        "a": ("correct", 1, [], (1000, 100)),
        "b": ("correct", 2, ["refusal"], (2000, 200)),
        "c": ("ungraded", 2, ["schema", "schema"], (2000, 200)),
        "d": ("correct", 2, ["max_tokens"], (2000, 200)),
        "e": ("ungraded", 2, ["errored", "expired"], (0, 0)),
        "f": ("correct", 2, ["model_mismatch"], (2000, 200)),
        "g": ("correct", 1, [], (1000, 100)),
    }
    assert set(results) == set(keys.values())
    for q, (label, attempts, failures, tokens) in expected.items():
        result = results[keys[q]]
        assert result.key == keys[q]
        assert (result.label, result.attempts, list(result.failures)) == (
            label,
            attempts,
            failures,
        ), q
        assert (result.usage.input_tokens, result.usage.output_tokens) == tokens, q
        assert result.reason == ("ok" if label == "correct" else None), q

    # One batch of a to f, then the retry batch of b to f, then group 2's batch.
    made = creates(events)
    assert len(made) == 3
    (_, first), (_, retry), (i_group2, group2) = made
    assert sorted(first[2]) == sorted(ids[q] for q in "abcdef")
    assert sorted(retry[2]) == sorted(ids[q] for q in "bcdef")
    assert group2[2] == [ids["g"]]

    # Every request is {"custom_id", "params"}, its params grader_request of its prompt.
    by_id = {ids[q]: q for q in keys}
    batches = client.messages.batches.batches
    for _, event in made:
        for request in batches[event[1]]:
            q = by_id[request["custom_id"]]
            assert set(request) == {"custom_id", "params"}
            assert request["params"] == requests[keys[q]]
            assert request["params"] == grader_request(prompts[q])

    # Before each create: a reservation for each request, #1 in a first batch and #2 in the
    # retry batch, of exactly the bound at the batch price (tolerance 1e-12), 0.042024:
    # (432 + 100) x $2 + 4,096 x $10 per million.
    for event, attempt in ((first, 1), (retry, 2), (group2, 1)):
        snapshot = event[3]
        for custom_id in event[2]:
            reserved = lines_of(snapshot, f"{custom_id}#{attempt}", "reserve")
            assert len(reserved) == 1, (custom_id, attempt)
            params = requests[keys[by_id[custom_id]]]
            assert abs(reserved[0]["usd"] - batch_bound(params)) <= 1e-12, custom_id
            assert abs(reserved[0]["usd"] - 0.042024) <= 1e-12, custom_id

    # Each attempt is reserved once and settled once from its result: at 0.003 for every
    # succeeded result, f's first included (SPEC 12.6), and at 0 for errored and expired.
    final = read_jsonl(ledger)
    attempts = [f"{ids[q]}#1" for q in "abcdefg"] + [f"{ids[q]}#2" for q in "bcdef"]
    assert sorted(line["key"] for line in final if line["kind"] == "reserve") == sorted(attempts)
    assert sorted(line["key"] for line in final if line["kind"] == "settle") == sorted(attempts)
    settled_from_usage = [f"{ids[q]}#1" for q in "abcdfg"] + [f"{ids[q]}#2" for q in "bcdf"]
    for key in settled_from_usage:
        assert abs(lines_of(final, key, "settle")[0]["usd"] - SETTLED_BATCH_USD) <= 1e-12, key
    for key in (f"{ids['e']}#1", f"{ids['e']}#2"):  # errored, then expired
        assert lines_of(final, key, "settle")[0]["usd"] == 0, key

    # Polled every 60 s: a sleep of 60 between the two polls of each batch.
    for _, event in made:
        i_open = events.index(("retrieve", event[1], "in_progress"))
        i_ended = events.index(("retrieve", event[1], "ended"))
        assert ("sleep", 60) in events[i_open + 1 : i_ended], event[1]

    # Group 2 starts only after group 1's retry batch has ended.
    assert events.index(("retrieve", retry[1], "ended")) < i_group2

    # The batch log (SPEC 11.1, step 3): one line per batch once it has ended, the custom
    # ids in the order sent, the times from the fake now.
    assert read_jsonl(batch_log) == [
        {"batch_id": event[1], "custom_ids": event[2], "created_utc": NOW_UTC, "ended_utc": NOW_UTC}
        for event in (first, retry, group2)
    ]


class FakeBatchesWithGaps(FakeBatches):
    """The fake of T11.3, in which a scripted result of None leaves the request out of its
    batch's results: the batch gives no entry for it."""

    def results(self, batch_id, **kwargs):
        for entry in super().results(batch_id, **kwargs):
            if entry.result is not None:
                yield entry


def unknown_result() -> SimpleNamespace:
    """An entry's result of a type that SPEC 11.1 does not name."""
    return SimpleNamespace(type="unknown")


def succeeded_with_cache_writes(tokens: int) -> SimpleNamespace:
    """A succeeded result with a valid grade whose usage also has cache_creation_input_tokens
    and, like every usage of this fake, no cache_creation."""
    result = succeeded()
    result.message.usage.cache_creation_input_tokens = tokens
    assert not hasattr(result.message.usage, "cache_creation")
    return result


def test_t11_3_a_result_missing_or_of_an_unknown_type(tmp_path, monkeypatch, caplog):
    """T11.3, a result missing, or of an unknown type (SPEC 11.1, step 3; 12.6): each counts
    as errored, with no usage, and is retried; cache writes without a split are priced as
    5-minute writes."""
    monkeypatch.chdir(tmp_path)
    caplog.set_level(logging.WARNING, logger="filings.grade")
    ledger = tmp_path / "spend.jsonl"
    keys = {q: ("single", "nemotron-off", q) for q in "hij"}
    requests = {keys[q]: grader_request(f"Grader prompt {q}.") for q in keys}
    ids = {q: cid(keys[q]) for q in keys}
    script = {
        ids["h"]: [None, succeeded()],  # no entry in the first batch's results
        ids["i"]: [unknown_result(), succeeded()],
        ids["j"]: [succeeded_with_cache_writes(1000), succeeded()],
    }
    events: list = []
    batches = FakeBatchesWithGaps(events, ledger, script)
    client = SimpleNamespace(messages=SimpleNamespace(batches=batches))
    budget = Budget(limit_usd=10, ledger=ledger, now=fixed_now())

    results = grade_all(
        client,
        requests,
        budget,
        now=fixed_now(),
        sleep=recording_sleep(events),
        rand=lambda: 0.5,
        batch_log=tmp_path / "grades" / "batches.jsonl",
    )

    # The first batch holds h, i and j; the retry batch exactly h and i.
    made = creates(events)
    assert len(made) == 2
    (_, first), (_, retry) = made
    assert sorted(first[2]) == sorted(ids.values())
    assert sorted(retry[2]) == sorted([ids["h"], ids["i"]])

    # h and i are graded after 2 attempts, each with the failure errored from its first; j
    # after 1 attempt.
    assert set(results) == set(keys.values())
    for q in "hi":
        result = results[keys[q]]
        assert (result.label, result.attempts, list(result.failures)) == (
            "correct",
            2,
            ["errored"],
        ), q
    result = results[keys["j"]]
    assert (result.label, result.attempts, list(result.failures)) == ("correct", 1, [])

    # h's and i's first attempts are settled at 0. j's is settled at 0.0055: 1,000 × $2 +
    # 100 × $10 + 1,000 × $2.50 per million, the batch price, with its cache writes at the
    # 5-minute price (tolerance 1e-12).
    final = read_jsonl(ledger)
    for q in "hi":
        assert [line["usd"] for line in lines_of(final, f"{ids[q]}#1", "settle")] == [0], q
    settled = lines_of(final, f"{ids['j']}#1", "settle")
    assert len(settled) == 1
    assert abs(settled[0]["usd"] - 0.0055) <= 1e-12

    # For each of h and i, a WARNING record of filings.grade, with the first batch's id.
    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.name == "filings.grade" and record.levelno == logging.WARNING
    ]
    for q in "hi":
        assert f"batch {first[1]} gave no result for {ids[q]}; taken as errored" in warnings, q


# --- T11.10, T11.12: batches and the budget ---------------------------------------------


def four_requests() -> dict:
    return {key: grader_request("G") for key in FOUR_KEYS}


def g_bound() -> float:
    """b of T11.10 and T11.12: grader_request("G") is 417 bytes, its bound 0.041994.

    (417 + 100) x $2 + 4,096 x $10 per million, at the batch price (SPEC 15).
    """
    params = grader_request("G")
    assert request_bytes(params) == 417
    assert params["max_tokens"] == 4096  # T11.1
    bound = batch_bound(params)
    assert abs(bound - 0.041994) <= 1e-12
    return bound


def test_t11_10_a_batch_waits_for_the_one_in_flight(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ledger = tmp_path / "spend.jsonl"
    limit = 1.5 * (2 * g_bound())
    assert abs(limit - 0.125982) <= 1e-12
    events: list = []
    client = fake_batch_client(events, ledger)
    budget = Budget(limit_usd=limit, ledger=ledger, now=fixed_now())

    results = grade_all(
        client,
        four_requests(),
        budget,
        now=fixed_now(),
        sleep=recording_sleep(events),
        rand=lambda: 0.5,
        batch_size=2,
        batch_log=tmp_path / "batches.jsonl",
    )

    made = creates(events)
    assert len(made) == 2
    (_, first), (i_second, second) = made
    assert sorted(first[2]) == sorted(cid(k) for k in FOUR_IN_GRADING_ORDER[:2])
    assert sorted(second[2]) == sorted(cid(k) for k in FOUR_IN_GRADING_ORDER[2:])
    assert events.index(("retrieve", first[1], "ended")) < i_second
    for custom_id in first[2]:
        assert len(lines_of(second[3], f"{custom_id}#1", "settle")) == 1
    assert set(results) == set(FOUR_KEYS)
    for key in FOUR_KEYS:
        assert (results[key].label, list(results[key].failures)) == ("correct", [])
    assert budget.stopped is False


def test_t11_10_a_limit_below_one_request(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ledger = tmp_path / "spend.jsonl"
    events: list = []
    client = fake_batch_client(events, ledger)
    budget = Budget(limit_usd=0.5 * g_bound(), ledger=ledger, now=fixed_now())

    results = grade_all(
        client,
        four_requests(),
        budget,
        now=fixed_now(),
        sleep=recording_sleep(events),
        rand=lambda: 0.5,
        batch_size=2,
        batch_log=tmp_path / "batches.jsonl",
    )

    assert creates(events) == []
    assert set(results) == set(FOUR_KEYS)
    for key in FOUR_KEYS:
        assert (results[key].label, list(results[key].failures)) == ("ungraded", ["budget"])
        assert results[key].attempts == 0  # never sent (SPEC 16)


def test_t11_12_a_batch_that_does_not_fit_shrinks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ledger = tmp_path / "spend.jsonl"
    events: list = []
    client = fake_batch_client(events, ledger)
    budget = Budget(limit_usd=1.5 * g_bound(), ledger=ledger, now=fixed_now())

    results = grade_all(
        client,
        four_requests(),
        budget,
        now=fixed_now(),
        sleep=recording_sleep(events),
        rand=lambda: 0.5,
        batch_size=2,
        batch_log=tmp_path / "batches.jsonl",
    )

    made = creates(events)
    assert [event[2] for _, event in made] == [[cid(k)] for k in FOUR_IN_GRADING_ORDER]
    for (_, previous), (i_next, following) in zip(made, made[1:], strict=False):
        assert events.index(("retrieve", previous[1], "ended")) < i_next
        settled = lines_of(following[3], f"{previous[2][0]}#1", "settle")
        assert len(settled) == 1
        assert abs(settled[0]["usd"] - SETTLED_BATCH_USD) <= 1e-12
    assert set(results) == set(FOUR_KEYS)
    for key in FOUR_KEYS:
        assert (results[key].label, list(results[key].failures)) == ("correct", [])


# --- T11.11: the live way ---------------------------------------------------------------


class FakeLiveMessages:
    """messages.stream(**params) returns an async context manager (T11.11)."""

    def __init__(self) -> None:
        self.stream_calls: list[dict] = []
        self.create_calls: list[dict] = []
        self.open = 0
        self.max_open = 0

    def create(self, **kwargs):
        self.create_calls.append(kwargs)
        raise AssertionError("grade_live must not call messages.create")

    def stream(self, **params):
        self.stream_calls.append(copy.deepcopy(params))
        return FakeLiveStream(self)


class FakeLiveStream:
    def __init__(self, messages: FakeLiveMessages) -> None:
        self.messages = messages

    async def __aenter__(self):
        self.messages.open += 1
        self.messages.max_open = max(self.messages.max_open, self.messages.open)
        return self

    async def __aexit__(self, *exc_info) -> bool:
        self.messages.open -= 1
        return False

    async def get_final_message(self):
        await asyncio.sleep(0)
        return grade_message()


def test_t11_11_grade_live(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ledger = tmp_path / "spend.jsonl"
    keys = [("single", "nemotron-off" if i % 2 else "haiku-1", f"q{i}") for i in range(10)]
    requests = {key: grader_request(f"Grader prompt {key[2]}.", 32768) for key in keys}
    messages = FakeLiveMessages()
    client = SimpleNamespace(messages=messages)
    budget = Budget(limit_usd=20, ledger=ledger, now=fixed_now())
    sleeps: list[float] = []

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    results = asyncio.run(
        grade_live(client, requests, budget, now=fixed_now(), sleep=sleep, rand=lambda: 0.5)
    )

    assert messages.create_calls == []
    assert len(messages.stream_calls) == 10
    for params in requests.values():
        assert params["max_tokens"] == 32768
        assert sum(call == params for call in messages.stream_calls) == 1
    assert messages.max_open <= 8
    assert set(results) == set(keys)
    for key in keys:
        assert (results[key].label, list(results[key].failures)) == ("correct", [])
    final = read_jsonl(ledger)
    expected = sorted(f"{cid(key)}#1" for key in keys)
    assert sorted(line["key"] for line in final if line["kind"] == "reserve") == expected
    assert sorted(line["key"] for line in final if line["kind"] == "settle") == expected


# --- T11.13, T11.14: the command, in temporary git repositories --------------------------

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}
GIT_UNSET = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")

DATASET_REL = "data/financebench/financebench_merged.jsonl"  # [sources].dataset_file

# SPEC 14: the ten files of mac_files.
MAC_FILES = (
    "config/eval.toml",
    "dev/questions.jsonl",
    "pins/bge-base-en-v1.5.sha256",
    "pins/dev.sha256",
    "pins/financebench.sha256",
    "pins/nemotron-nano-9b-v2-fp8.sha256",
    "prompts/answer.txt",
    "prompts/grader.txt",
    "pyproject.toml",
    "uv.lock",
)


@pytest.fixture
def isolated_git(monkeypatch):
    """The git commands of the test and of the code under test see no global or system
    git configuration."""
    for name, value in GIT_ENV.items():
        monkeypatch.setenv(name, value)
    for name in GIT_UNSET:
        monkeypatch.delenv(name, raising=False)


def git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in GIT_UNSET} | GIT_ENV
    done = subprocess.run(
        ["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done.stdout


def commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def jsonl(rows: list[dict]) -> str:
    return "".join(json.dumps(row) + "\n" for row in rows)


def files_under(root: Path) -> set[str]:
    """The files under root, as paths relative to it."""
    if not root.exists():
        return set()
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}


def tree_state(root: Path) -> dict[str, tuple]:
    """Every folder and file under root, each file with its mode, size, modification time
    and SHA-256 (None for a file the test may not read, such as the mode-000 dataset)."""
    state: dict[str, tuple] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        status = path.lstat()
        if path.is_dir():
            state[rel + "/"] = (status.st_mode,)
            continue
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except PermissionError:
            digest = None
        state[rel] = (status.st_mode, status.st_size, status.st_mtime_ns, digest)
    return state


def created(client) -> list[tuple[str, list[dict]]]:
    """The batches the fake client created, in order: (batch_id, requests)."""
    return list(client.messages.batches.batches.items())


def financebench_rows() -> list[dict]:
    """Two questions in the row format of SPEC 1: SPEC 1's synthetic row, and a second one
    made up in the same form, with a justification."""
    first = json.loads(spec_block("1", "json"))
    second = copy.deepcopy(first) | {
        "financebench_id": "financebench_id_99902",
        "question_type": "domain-relevant",
        "question": "Which product line does Acme name as its largest?",
        "answer": "Widgets",
        "justification": "The segment note names widgets as the largest product line.",
        "evidence": [
            {
                "evidence_text": "Widgets are our largest product line.",
                "doc_name": "ACME_2022_10K",
                "evidence_page_num": 7,
                "evidence_text_full_page": "Widgets are our largest product line. Gadgets follow.",
            }
        ],
    }
    return [first, second]


def answered_row(qid: str, visible: str, *, claude: bool) -> dict:
    """An answered row in the format of SPEC 16, made up: a Claude row or a vLLM row."""
    row = {
        "id": qid,
        "prompt_sha256": hashlib.sha256(f"A synthetic prompt for {qid}.".encode()).hexdigest(),
        "status": "answered",
        "reason": None,
        "attempts": 1,
        "visible_answer": visible,
        "final_answer": visible.rpartition("Final answer:")[2].strip(),
        "citations": [],
        "bad_citations": 0,
        "declined": False,
        "flags": [],
        "stop_reason": "end_turn" if claude else "stop",
        "refusal_category": None,
        "model": "claude-haiku-5-5" if claude else "nemotron-fp8",
        "response_id": f"msg_synthetic_{qid}" if claude else None,
        "input_tokens": 5000,
        "output_tokens": 300,
        "cache_write_5m": 0,
        "cache_write_1h": 0,
        "cache_read": 0,
        "ttfa": 1.25,
        "total": 2.5,
        "cost_usd": 0.00065 if claude else None,  # 5,000 × $0.10 + 300 × $0.50 per million
    }
    assert set(row) == ANSWER_ROW_KEYS
    return row


def error_row(qid: str) -> dict:
    """A Claude row with the status error, in the format of SPEC 16, made up."""
    row = {
        "id": qid,
        "prompt_sha256": hashlib.sha256(f"A synthetic prompt for {qid}.".encode()).hexdigest(),
        "status": "error",
        "reason": "APIStatusError 529",
        "attempts": 6,
        "visible_answer": None,
        "final_answer": None,
        "citations": [],
        "bad_citations": 0,
        "declined": False,
        "flags": [],
        "stop_reason": None,
        "refusal_category": None,
        "model": None,
        "response_id": None,
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_write_5m": 0,
        "cache_write_1h": 0,
        "cache_read": 0,
        "ttfa": None,
        "total": None,
        "cost_usd": 0.0,
    }
    assert set(row) == ANSWER_ROW_KEYS
    return row


def assert_graded_row(row: dict, key: tuple[str, str, str]) -> None:
    """A grade row of SPEC 16 for a valid grade on the first try, at usage 1,000 and 100."""
    assert set(row) == GRADE_ROW_KEYS, key
    assert {name: value for name, value in row.items() if name != "usd"} == {
        "setting": key[0],
        "run": key[1],
        "id": key[2],
        "custom_id": cid(key),
        "label": "correct",
        "reason": "ok",
        "attempts": 1,
        "failures": [],
        "input_tokens": 1000,
        "output_tokens": 100,
    }, key
    assert abs(row["usd"] - SETTLED_BATCH_USD) <= 1e-12, key


def grader_params(question: str, answer: str, justification: str, visible: str) -> dict:
    """SPEC 11.1: the params of a grade, with [grader].max_tokens 4096, grader_request's default."""
    return grader_request(render_grader_prompt(question, answer, justification, visible))


# T11.13: three items of SPEC 21's form on APPLE_2022_10K, and the answers of haiku-1.
DEV_VISIBLE = {
    "dev-01": "The example table gives a total of 1,234 for 2022.\nFinal answer: $1,234 million",
    "dev-02": "The note says the segment sells example widgets.\nFinal answer: example widgets",
}


def dev_items() -> list[dict]:
    """SPEC 21's synthetic line, dev-01, and two more items made up in the same form."""
    return [
        json.loads(spec_block("21", "json", 1)),
        {
            "dev_id": "dev-02",
            "doc_id": "APPLE_2022_10K",
            "question": "What does the example note say that the segment sells?",
            "answer": "Example widgets",
            "evidence": [{"page": 4, "quote": "The segment sells example widgets."}],
            "question_type": "domain-relevant",
            "answer_kind": "words",
        },
        {
            "dev_id": "dev-03",
            "doc_id": "APPLE_2022_10K",
            "question": "By how much did the example total grow from 2021 to 2022, in USD million?",
            "answer": "$34",
            "evidence": [{"page": 3, "quote": "Total 1,200"}, {"page": 3, "quote": "Total 1,234"}],
            "question_type": "novel-generated",
            "answer_kind": "number",
        },
    ]


def make_dev_repo(path: Path) -> Path:
    """The repository of T11.13: one commit, no config/freeze.json, no ledger, and the
    handmade FinanceBench file with mode 000 (T14.9), under data/, which .gitignore leaves
    out as the project's does. pyproject.toml is the project's own (SPEC 16, packages)."""
    files = {
        ".gitignore": "data/\n",
        "config/eval.toml": spec_block("23.3", "toml"),
        "prompts/grader.txt": spec_block("11.1", "text"),
        "dev/documents.json": json.dumps([json.loads(spec_block("21", "json", 0))]) + "\n",
        "dev/questions.jsonl": jsonl(dev_items()),
        "results/answers/dev/haiku-1.jsonl": jsonl(
            [
                answered_row("dev-01", DEV_VISIBLE["dev-01"], claude=True),
                answered_row("dev-02", DEV_VISIBLE["dev-02"], claude=True),
                error_row("dev-03"),
            ]
        ),
    }
    for rel, text in files.items():
        write(path / rel, text)
    shutil.copyfile(ROOT / "pyproject.toml", path / "pyproject.toml")
    git(path, "init", "-q", "-b", "main")
    commit_all(path, "Add the synthetic repository")
    dataset = path / DATASET_REL
    write(dataset, jsonl(financebench_rows()))
    dataset.chmod(0)
    return path


def test_t11_13_the_development_grading_through_main(tmp_path, monkeypatch, isolated_git):
    """T11.13 (SPEC 11.1, 15, 16, 21, 23.1): --setting dev twice, then with --repeat too."""
    repo = make_dev_repo(tmp_path / "repo")
    monkeypatch.chdir(repo)
    head = git(repo, "rev-parse", "HEAD").strip()
    assert git(repo, "rev-list", "--count", "HEAD").strip() == "1"
    assert not (repo / "config/freeze.json").exists()
    ledger = repo / "results/spend.jsonl"
    assert not ledger.exists()
    with pytest.raises(PermissionError):  # mode 000: any open of the file raises
        (repo / DATASET_REL).read_bytes()

    events: list = []
    client = fake_batch_client(events, ledger)
    fakes = {
        "client": client,
        "now": fixed_now(),
        "sleep": recording_sleep(events),
        "rand": lambda: 0.5,
    }
    argv = ["--setting", "dev", "--budget-usd", "1"]

    assert filings.grade.main(argv, **fakes) == 0

    # One batch, of the two answered rows, in group 2's order, with SPEC 11.1's params.
    ids = ["dev__haiku-1__dev-01", "dev__haiku-1__dev-02"]
    order = [0, 1]
    random.Random(20261215).shuffle(order)
    assert order == [0, 1]  # TESTING's premise: dev-01, then dev-02
    batches = created(client)
    assert [[request["custom_id"] for request in sent] for _, sent in batches] == [ids]
    items = {item["dev_id"]: item for item in dev_items()}
    for request in batches[0][1]:
        qid = request["custom_id"].rpartition("__")[2]
        item = items[qid]
        assert set(request) == {"custom_id", "params"}
        assert request["params"] == grader_params(
            item["question"], item["answer"], "", DEV_VISIBLE[qid]
        )

    grades = repo / "results/grades"
    written = {"dev/grader.jsonl", "dev/grader-meta.json", "dev/batches.jsonl"}
    assert files_under(grades) == written
    rows = read_jsonl(grades / "dev/grader.jsonl")
    keys = [("dev", "haiku-1", "dev-01"), ("dev", "haiku-1", "dev-02")]
    assert [(row["setting"], row["run"], row["id"]) for row in rows] == keys
    for row, key in zip(rows, keys, strict=True):
        assert_graded_row(row, key)

    meta = json.loads((grades / "dev/grader-meta.json").read_text(encoding="utf-8"))
    assert set(meta) == GRADE_META_KEYS
    assert meta["command"] == ["filings.grade", "--setting", "dev", "--budget-usd", "1"]
    assert (meta["freeze_commit"], meta["freeze_sha256"], meta["amendments"]) == (None, None, [])
    assert meta["head"] == head
    assert (meta["started_utc"], meta["ended_utc"]) == (NOW_UTC, NOW_UTC)
    assert meta["budget_usd"] == 1
    assert meta["ledger_total_start"] == 0  # no ledger yet (SPEC 15)
    assert meta["budget_stopped"] is False

    assert read_jsonl(grades / "dev/batches.jsonl") == [
        {"batch_id": batches[0][0], "custom_ids": ids, "created_utc": NOW_UTC, "ended_utc": NOW_UTC}
    ]

    lines = read_jsonl(ledger)
    assert sorted((line["key"], line["kind"]) for line in lines) == sorted(
        (f"{custom_id}#1", kind) for custom_id in ids for kind in ("reserve", "settle")
    )
    for line in lines:
        assert set(line) == LEDGER_KEYS
        assert (line["command"], line["time"]) == ("filings.grade", NOW_UTC)
        if line["kind"] == "settle":
            assert abs(line["usd"] - SETTLED_BATCH_USD) <= 1e-12

    # The second development pass grades both rows again (SPEC 11.1, --setting dev).
    assert filings.grade.main(argv, **fakes) == 0

    assert [[request["custom_id"] for request in sent] for _, sent in created(client)] == [
        ids,
        ids,
    ]
    assert files_under(grades) == written
    assert read_jsonl(grades / "dev/grader.jsonl") == rows
    assert len(read_jsonl(grades / "dev/batches.jsonl")) == 2
    lines = read_jsonl(ledger)
    assert len(lines) == 8
    for custom_id in ids:
        for kind in ("reserve", "settle"):
            assert len(lines_of(lines, f"{custom_id}#1", kind)) == 2, (custom_id, kind)

    # --setting dev with --repeat: argparse refuses it before the lock, which the test
    # holds, so that taking it would raise RuntimeError (SPEC 15) instead of exiting 2.
    # The fakes are passed as before, so that nothing could reach the API.
    lock = os.open(repo / "data/api.lock", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = tree_state(repo)
        status = exit_status(
            lambda args: filings.grade.main(args, **fakes),
            ["--setting", "dev", "--repeat", "--budget-usd", "1"],
        )
        after = tree_state(repo)
    finally:
        os.close(lock)
    assert status == 2
    assert after == before
    assert len(created(client)) == 2


# T11.14: the visible answers of the three runs, for the two questions.
TEST_SET_VISIBLE = {
    "nemotron-off": {
        "financebench_id_99901": "Acme shipped 1,200 widgets in FY2022.\nFinal answer: 1,200",
        "financebench_id_99902": "Final answer: widgets",
    },
    "haiku-1": {
        "financebench_id_99901": "The filing gives 1,200 widgets shipped.\nFinal answer: 1,200",
        "financebench_id_99902": "The segment note names widgets.\nFinal answer: Widgets",
    },
    "haiku-1-repeat": {
        "financebench_id_99901": "Final answer: 1,200 widgets",
        "financebench_id_99902": "Widgets lead the product lines.\nFinal answer: widgets",
    },
}


def write_answers(repo: Path, run: str) -> None:
    rows = [
        answered_row(qid, visible, claude=run != "nemotron-off")
        for qid, visible in TEST_SET_VISIBLE[run].items()
    ]
    write(repo / f"results/answers/single/{run}.jsonl", jsonl(rows))


def make_frozen_repo(path: Path) -> tuple[Path, str]:
    """The repository of T11.14, whose gate passes (SPEC 14, as in T14.2): the ten files of
    mac_files, with config/eval.toml and prompts/grader.txt as SPEC gives them; the freeze
    commit F, whose freeze.json pins the handmade dataset; then a commit with the answer
    rows of nemotron-off and haiku-1, outside the frozen paths. The dataset is untracked,
    under data/, which .gitignore leaves out as the project's does. Returns F."""
    rows = financebench_rows()
    dataset = path / DATASET_REL
    write(dataset, jsonl(rows))
    ids = [row["financebench_id"] for row in rows]
    files = {
        ".gitignore": "data/\n",
        "config/eval.toml": spec_block("23.3", "toml"),
        "dev/questions.jsonl": jsonl([json.loads(spec_block("21", "json", 1))]),
        "pins/bge-base-en-v1.5.sha256": f"{'1' * 64}  models/bge-base-en-v1.5/onnx/model.onnx\n",
        "pins/dev.sha256": f"{'2' * 64}  data/dev/pdfs/APPLE_2022_10K.pdf\n",
        "pins/financebench.sha256": f"{sha256_file(dataset)}  {DATASET_REL}\n",
        "pins/nemotron-nano-9b-v2-fp8.sha256": f"{'4' * 64}  config.json\n",
        "prompts/answer.txt": "A synthetic answer prompt.\n",
        "prompts/grader.txt": spec_block("11.1", "text"),
        "uv.lock": "version = 1\n",
        "docs/SPEC.md": "# A synthetic specification\n",
        "LOG.md": "# A synthetic log\n",
    }
    for rel, text in files.items():
        write(path / rel, text)
    shutil.copyfile(ROOT / "pyproject.toml", path / "pyproject.toml")
    git(path, "init", "-q", "-b", "main")
    commit_all(path, "Add the synthetic repository")

    freeze = {
        "schema": "filings-rag-mcp/freeze/1",
        "frozen_utc": "2027-01-04T15:00:00Z",
        "dataset": {
            "repo": "PatronusAI/financebench",
            "revision": "e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
            "file": DATASET_REL,
            "sha256": sha256_file(dataset),
            "question_list_sha256": hashlib.sha256(
                ("\n".join(ids) + "\n").encode("utf-8")
            ).hexdigest(),
        },
        "pdfs": {
            "repo": "patronus-ai/financebench",
            "commit": "cc39aeb4afdf33909ee1412188bf89035950c2eb",
        },
        "embedding": {
            "repo": "BAAI/bge-base-en-v1.5",
            "revision": "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a",
        },
        "mac_files": {rel: sha256_file(path / rel) for rel in MAC_FILES},
        "host": {
            "model": {
                "repo": "nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8",
                "revision": "8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0",
                "dir": "~/work/models/nemotron-nano-9b-v2-fp8",
                "pins": "pins/nemotron-nano-9b-v2-fp8.sha256",
            },
            "vllm": {
                "version": "0.35.0",
                "env": "~/work/llm-envs/vllm-0.35.0",
                "pip_freeze_sha256": hashlib.sha256(b"vllm==0.35.0\n").hexdigest(),
            },
        },
    }
    write(path / "config/freeze.json", json.dumps(freeze, indent=2) + "\n")
    write(path / "docs/amendments.json", "[]\n")
    freeze_commit = commit_all(path, "Freeze")

    for run in ("nemotron-off", "haiku-1"):
        write_answers(path, run)
    commit_all(path, "Add the synthetic answers")
    return path, freeze_commit


def test_t11_14_the_test_sets_grading_run_twice(tmp_path, monkeypatch, isolated_git):
    """T11.14 (SPEC 11.1, 14, 16): the second run grades only the rows not yet graded."""
    repo, freeze_commit = make_frozen_repo(tmp_path / "repo")
    monkeypatch.chdir(repo)
    head = git(repo, "rev-parse", "HEAD").strip()
    freeze_sha256 = sha256_file(repo / "config/freeze.json")
    questions = {row["financebench_id"]: row for row in financebench_rows()}
    qids = sorted(questions)

    def expected_params(key: tuple[str, str, str]) -> dict:
        question = questions[key[2]]
        return grader_params(
            question["question"],
            question["answer"],
            question["justification"] or "",  # null is "" (SPEC 1)
            TEST_SET_VISIBLE[key[1]][key[2]],
        )

    events: list = []
    client = fake_batch_client(events, repo / "results/spend.jsonl")
    argv = ["--budget-usd", "1"]
    first_now = datetime(2027, 1, 20, 10, 0, 0, tzinfo=UTC)
    second_now = datetime(2027, 1, 21, 10, 0, 0, tzinfo=UTC)

    def run(moment: datetime) -> int:
        return filings.grade.main(
            argv,
            client=client,
            now=fixed_now(moment),
            sleep=recording_sleep(events),
            rand=lambda: 0.5,
        )

    assert run(first_now) == 0

    # The four requests of nemotron-off and haiku-1, and their four rows, sorted.
    first_keys = [("single", r, qid) for r in ("haiku-1", "nemotron-off") for qid in qids]
    batches = created(client)
    assert len(batches) == 1
    assert sorted(request["custom_id"] for request in batches[0][1]) == [
        cid(key) for key in first_keys
    ]
    by_id = {cid(key): key for key in first_keys}
    for request in batches[0][1]:
        assert request["params"] == expected_params(by_id[request["custom_id"]])
    grades = repo / "results/grades"
    first_rows = read_jsonl(grades / "grader.jsonl")
    assert [(row["setting"], row["run"], row["id"]) for row in first_rows] == first_keys
    for row, key in zip(first_rows, first_keys, strict=True):
        assert_graded_row(row, key)
    meta = json.loads((grades / "grader-meta.json").read_text(encoding="utf-8"))
    assert meta["ledger_total_start"] == 0

    # A repeat of haiku-1 is added; the second call sends its two requests only.
    write_answers(repo, "haiku-1-repeat")
    assert run(second_now) == 0

    repeat_keys = [("single", "haiku-1-repeat", qid) for qid in qids]
    batches = created(client)
    assert len(batches) == 2
    assert sorted(request["custom_id"] for request in batches[1][1]) == [
        cid(key) for key in repeat_keys
    ]
    by_id = {cid(key): key for key in repeat_keys}
    for request in batches[1][1]:
        assert request["params"] == expected_params(by_id[request["custom_id"]])

    rows = read_jsonl(grades / "grader.jsonl")
    assert [(row["setting"], row["run"], row["id"]) for row in rows] == sorted(
        first_keys + repeat_keys
    )
    assert [row for row in rows if row["run"] != "haiku-1-repeat"] == first_rows
    for row in rows:
        if row["run"] == "haiku-1-repeat":
            assert_graded_row(row, (row["setting"], row["run"], row["id"]))

    # grader-meta.json is the second call's.
    meta = json.loads((grades / "grader-meta.json").read_text(encoding="utf-8"))
    assert set(meta) == GRADE_META_KEYS
    assert meta["command"] == ["filings.grade", "--budget-usd", "1"]
    assert (meta["freeze_commit"], meta["head"]) == (freeze_commit, head)
    assert (meta["freeze_sha256"], meta["amendments"]) == (freeze_sha256, [])
    assert (meta["started_utc"], meta["ended_utc"]) == (
        "2027-01-21T10:00:00Z",
        "2027-01-21T10:00:00Z",
    )
    assert meta["budget_usd"] == 1
    assert abs(meta["ledger_total_start"] - 0.012) <= 1e-12  # four settlements of $0.003
    assert meta["budget_stopped"] is False

    # One batch log line for each call's batch, and nothing under results/grades/dev/.
    assert read_jsonl(grades / "batches.jsonl") == [
        {
            "batch_id": batch_id,
            "custom_ids": [request["custom_id"] for request in sent],
            "created_utc": moment,
            "ended_utc": moment,
        }
        for (batch_id, sent), moment in zip(
            batches, ("2027-01-20T10:00:00Z", "2027-01-21T10:00:00Z"), strict=True
        )
    ]
    assert not (grades / "dev").exists()


# --- T11.17: the blind draw waits until both main runs are final --------------------------

# The two questions of T11.14's handmade file, in order, which its repeat answers; and the
# six other ids of T11.17's third case, made up: no question of that file has them.
REPEAT_QIDS = list(TEST_SET_VISIBLE["haiku-1-repeat"])
SIX_OTHER_IDS = [f"financebench_id_{n}" for n in range(99903, 99909)]
T11_17_COMMANDS = ("blind-packet", "grade-repeat")
T11_17_NOW = datetime(2027, 1, 22, 10, 0, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def t11_14_first_call_repo(tmp_path_factory) -> Path:
    """The repository of T11.14 as its first call leaves it, made once; each case of T11.17
    runs in a copy of it."""
    with pytest.MonkeyPatch.context() as patch:
        for name, value in GIT_ENV.items():
            patch.setenv(name, value)
        for name in GIT_UNSET:
            patch.delenv(name, raising=False)
        repo, _ = make_frozen_repo(tmp_path_factory.mktemp("t11_17") / "repo")
        patch.chdir(repo)
        events: list = []
        status = filings.grade.main(
            ["--budget-usd", "1"],
            client=fake_batch_client(events, repo / "results/spend.jsonl"),
            now=fixed_now(datetime(2027, 1, 20, 10, 0, 0, tzinfo=UTC)),
            sleep=recording_sleep(events),
            rand=lambda: 0.5,
        )
    assert status == 0
    # T11.14: the four rows of nemotron-off and haiku-1, sorted.
    rows = read_jsonl(repo / "results/grades/grader.jsonl")
    assert [(row["setting"], row["run"], row["id"]) for row in rows] == [
        ("single", run, qid) for run in ("haiku-1", "nemotron-off") for qid in REPEAT_QIDS
    ]
    return repo


def first_try_grade(key: tuple[str, str, str]) -> dict:
    """A grade row of SPEC 16 for a valid grade on the first try, at usage 1,000 and 100,
    as the fake of T11.3 gives it."""
    row = {
        "setting": key[0],
        "run": key[1],
        "id": key[2],
        "custom_id": cid(key),
        "label": "correct",
        "reason": "ok",
        "attempts": 1,
        "failures": [],
        "input_tokens": 1000,
        "output_tokens": 100,
        "usd": SETTLED_BATCH_USD,
    }
    assert set(row) == GRADE_ROW_KEYS
    return row


def write_grade_rows(repo: Path, rows: list[dict]) -> None:
    """results/grades/grader.jsonl with these rows, sorted by (setting, run, id) (SPEC 16)."""
    rows = sorted(rows, key=lambda row: (row["setting"], row["run"], row["id"]))
    write(repo / "results/grades/grader.jsonl", jsonl(rows))


def add_error_rows(repo: Path, run: str) -> None:
    """Six more rows in the run's answer file, each error, for the six other ids."""
    path = repo / f"results/answers/single/{run}.jsonl"
    write(path, jsonl(read_jsonl(path) + [error_row(qid) for qid in SIX_OTHER_IDS]))


def t11_17_copy(base: Path, dest: Path, case: int | None) -> Path:
    """A copy of the repository of T11.14 as its first call leaves it, with the change of
    T11.17's case, 1 to 8 in TESTING's order; None: no change."""
    shutil.copytree(base, dest, symlinks=True)
    grader = dest / "results/grades/grader.jsonl"
    if case == 1:  # haiku-1.jsonl taken out
        (dest / "results/answers/single/haiku-1.jsonl").unlink()
    elif case in (2, 8):  # grader.jsonl without its two rows of haiku-1
        if case == 8:  # in the third copy
            add_error_rows(dest, "haiku-1")
        write_grade_rows(dest, [row for row in read_jsonl(grader) if row["run"] != "haiku-1"])
    elif case == 5:  # grader.jsonl taken out
        grader.unlink()
    elif case in (3, 4, 6, 7):
        add_error_rows(dest, "haiku-1")  # the third copy
        if case != 3:  # the fourth: a repeat, with a grade for each of its two questions
            write_answers(dest, "haiku-1-repeat")
            repeat = [first_try_grade(("single", "haiku-1-repeat", qid)) for qid in REPEAT_QIDS]
            write_grade_rows(dest, read_jsonl(grader) + repeat)
        if case == 6:  # without the grade of the repeat's second question
            second = ("haiku-1-repeat", REPEAT_QIDS[1])
            write_grade_rows(
                dest, [row for row in read_jsonl(grader) if (row["run"], row["id"]) != second]
            )
        elif case == 7:  # six error rows of the repeat, for the six ids of the third
            add_error_rows(dest, "haiku-1-repeat")
    else:
        assert case is None, case
    return dest


def watched(repo: Path) -> dict[str, dict | None]:
    """private/ and results/grades/: None while the folder does not exist, else each folder
    and file under it, with its mode, size, modification time and SHA-256."""
    return {
        rel: tree_state(repo / rel) if (repo / rel).exists() else None
        for rel in ("private", "results/grades")
    }


def names_run(message: str, run: str) -> bool:
    """Whether the message names the run as a name of its own: haiku-1-repeat alone does not
    name haiku-1."""
    return re.search(rf"(?<![\w-]){re.escape(run)}(?![\w-])", message) is not None


def t11_17_command(command: str, client, events: list) -> int:
    """`filings.blind packet`, or `filings.grade --repeat --budget-usd 1` with the fakes."""
    if command == "blind-packet":
        return filings.blind.main(["packet"])
    return filings.grade.main(
        ["--repeat", "--budget-usd", "1"],
        client=client,
        now=fixed_now(T11_17_NOW),
        sleep=recording_sleep(events),
        rand=lambda: 0.5,
    )


# The six cases that wait: each with the texts that its message holds and the runs it names.
T11_17_WAITS = [
    pytest.param(1, ["results/answers/single/haiku-1.jsonl"], [], id="1-haiku-1-taken-out"),
    pytest.param(2, [], ["haiku-1"], id="2-haiku-1-not-graded"),
    pytest.param(
        3,
        ["not graded in full yet"],
        ["haiku-1", "haiku-1-repeat"],
        id="3-haiku-1-failed-no-repeat",
    ),
    pytest.param(5, ["results/grades/grader.jsonl"], [], id="5-grader-jsonl-taken-out"),
    pytest.param(
        6,
        ["not graded in full yet"],
        ["haiku-1", "haiku-1-repeat"],
        id="6-repeat-graded-in-part",
    ),
    pytest.param(7, ["failed too"], ["haiku-1", "haiku-1-repeat"], id="7-repeat-failed-too"),
]


@pytest.mark.parametrize("command", T11_17_COMMANDS)
@pytest.mark.parametrize(("case", "texts", "runs"), T11_17_WAITS)
def test_t11_17_the_draw_waits_until_both_main_runs_are_final(
    case, texts, runs, command, t11_14_first_call_repo, tmp_path, monkeypatch, isolated_git
):
    """T11.17 (SPEC 11.3, 13): while haiku-1 is not final, or grader.jsonl does not exist,
    both commands raise RuntimeError, naming why; the fake's create is never called, and no
    file under private/ or results/grades/ is written or changed."""
    repo = t11_17_copy(t11_14_first_call_repo, tmp_path / "repo", case)
    monkeypatch.chdir(repo)
    events: list = []
    client = fake_batch_client(events, repo / "results/spend.jsonl")
    before = watched(repo)

    with pytest.raises(RuntimeError) as excinfo:
        t11_17_command(command, client, events)

    message = str(excinfo.value)
    for text in texts:
        assert text in message, message
    for run in runs:
        assert names_run(message, run), (run, message)
    assert created(client) == []
    assert watched(repo) == before


@pytest.mark.parametrize("command", T11_17_COMMANDS)
def test_t11_17_of_two_reasons_the_one_listed_first_is_given(
    command, t11_14_first_call_repo, tmp_path, monkeypatch, isolated_git
):
    """T11.17's eighth case (SPEC 11.3): haiku-1 has two reasons at once, answered rows
    without a grade and 6 rows error. Each command raises the RuntimeError that it raises in
    the second case, with the same message, which does not name haiku-1-repeat and does not
    have the words `not graded in full yet`; the fake's create is never called, and no file
    under private/ or results/grades/ is written or changed."""
    raised = {}
    for case in (2, 8):
        repo = t11_17_copy(t11_14_first_call_repo, tmp_path / f"repo-{case}", case)
        monkeypatch.chdir(repo)
        events: list = []
        client = fake_batch_client(events, repo / "results/spend.jsonl")
        before = watched(repo)

        with pytest.raises(RuntimeError) as excinfo:
            t11_17_command(command, client, events)

        raised[case] = (type(excinfo.value), str(excinfo.value))
        assert created(client) == [], case
        assert watched(repo) == before, case

    assert raised[8] == raised[2]
    message = raised[8][1]
    assert names_run(message, "haiku-1"), message
    assert not names_run(message, "haiku-1-repeat"), message
    assert "not graded in full yet" not in message, message


@pytest.mark.parametrize("command", T11_17_COMMANDS)
@pytest.mark.parametrize(
    "case", [pytest.param(4, id="4-repeat-stands-in"), pytest.param(None, id="as-t11-14-left-it")]
)
def test_t11_17_the_draw_is_reached_once_both_main_runs_are_final(
    case, command, t11_14_first_call_repo, tmp_path, monkeypatch, isolated_git
):
    """T11.17's fourth case (SPEC 11.3, 13), and the repository as T11.14's first call leaves
    it: both main runs are final, so neither command raises RuntimeError. The draw is
    reached, and each raises the ValueError of a stratified pool of fewer than 2 ids (SPEC
    11.3, step 2), naming the run and the type: with every label correct, D is empty, and
    the first pool drawn, nemotron-off's domain-relevant ids, holds one id."""
    repo = t11_17_copy(t11_14_first_call_repo, tmp_path / "repo", case)
    monkeypatch.chdir(repo)
    events: list = []
    client = fake_batch_client(events, repo / "results/spend.jsonl")

    with pytest.raises(ValueError) as excinfo:
        t11_17_command(command, client, events)

    message = str(excinfo.value)
    assert names_run(message, "nemotron-off"), message
    assert "domain-relevant" in message, message
