"""TESTING 11: the grader requests, the grading order and grading (SPEC 11.1, 15, 16, 23.1).

The Claude client is a fake that records its calls (TESTING, harness). Its objects are
`types.SimpleNamespace` with the SDK's attribute names (T11.3). Every text is synthetic.
"""

from __future__ import annotations

import ast
import asyncio
import copy
import json
import random
from types import SimpleNamespace

from testsupport import expect_error, spec_block

from filings.budget import Budget, request_bound_usd
from filings.claude import GRADE_SCHEMA, grader_request
from filings.grade import Grade, grade_all, grade_live, grading_groups, grading_order, parse_grade

GRADER_MODEL = "claude-opus-5-5"
VALID_GRADE = '{"label": "correct", "reason": "ok"}'
SCHEMA_FAIL = '{"label": "maybe", "reason": "no"}'

# SPEC 1: claude-opus-5-5 at $4 input and $20 output per million tokens; the Message
# Batches API at 50 % of every price.
OPUS_BATCH_INPUT = 2.0 / 1e6
OPUS_BATCH_OUTPUT = 10.0 / 1e6
# Usage input 1,000 and output 100 at the batch price: 0.002 + 0.001 (T11.12).
SETTLED_BATCH_USD = 0.003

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


def spec_grade_schema() -> dict:
    """GRADE_SCHEMA as SPEC 11.1 writes it (its second Python block)."""
    name, _, value = spec_block("11.1", "python", 1).partition("=")
    assert name.strip() == "GRADE_SCHEMA"
    return ast.literal_eval(value.strip())


def cid(key: tuple[str, str, str]) -> str:
    """The custom_id of SPEC 11.1: <setting>__<run>__<id>."""
    return "__".join(key)


def read_ledger(path) -> list[dict]:
    """The lines of a ledger in the format of SPEC 15."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def lines_of(ledger: list[dict], key: str, kind: str) -> list[dict]:
    return [line for line in ledger if line["key"] == key and line["kind"] == kind]


def batch_bound_near(params: dict) -> float:
    """The bound of SPEC 15 at the batch price, with the request's bytes counted as
    `json.dumps(params)`. SPEC does not fix how the request bytes are serialized, so
    the tests compare reservations with it within 0.001 USD (500 bytes)."""
    request_bytes = len(json.dumps(params).encode("utf-8"))
    return (request_bytes + 100) * OPUS_BATCH_INPUT + params["max_tokens"] * OPUS_BATCH_OUTPUT


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        self.t += 1.0
        return self.t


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

    `script[custom_id]` gives the result of each batch that the custom_id is sent in,
    in order. Every call goes into `events`, with a copy of the ledger at each create.
    """

    def __init__(self, script: dict[str, list], ledger, events: list) -> None:
        self.script = script
        self.ledger = ledger
        self.events = events
        self.sent: dict[str, int] = {}
        self.batches: dict[str, list[dict]] = {}
        self.entries: dict[str, list] = {}
        self.polls: dict[str, int] = {}

    def create(self, *, requests, **kwargs):
        batch_id = f"batch_{len(self.batches) + 1}"
        requests = copy.deepcopy(list(requests))
        entries = []
        for request in requests:
            n = self.sent.get(request["custom_id"], 0)
            self.sent[request["custom_id"]] = n + 1
            entries.append(
                SimpleNamespace(
                    custom_id=request["custom_id"], result=self.script[request["custom_id"]][n]
                )
            )
        self.batches[batch_id] = requests
        self.entries[batch_id] = entries
        self.events.append(
            ("create", batch_id, [r["custom_id"] for r in requests], read_ledger(self.ledger))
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


def fake_batch_client(script: dict[str, list], ledger, events: list) -> SimpleNamespace:
    return SimpleNamespace(messages=SimpleNamespace(batches=FakeBatches(script, ledger, events)))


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
        "max_tokens": 8192,
        "thinking": {"type": "adaptive"},
        "output_config": {
            "effort": "high",
            "format": {"type": "json_schema", "schema": spec_grade_schema()},
        },
        "messages": [{"role": "user", "content": "G"}],
    }


def test_t11_2_parse_grade_accepts_a_valid_grade():
    assert parse_grade('{"label": "correct", "reason": "ok"}') == Grade("correct", "ok")


def test_t11_2_parse_grade_rejects_what_fails_the_schema():
    for text in (
        '{"label": "maybe", "reason": ""}',
        '{"label": "correct"}',
        '{"label": "correct", "reason": "ok", "extra": "x"}',
    ):
        expect_error(parse_grade, text)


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
    ledger = tmp_path / "spend.jsonl"
    ledger.write_text("", encoding="utf-8")
    runs = {"a": "nemotron-off", "b": "nemotron-off", "c": "nemotron-off"}
    runs |= {"d": "haiku-1", "e": "haiku-1", "f": "haiku-1"}
    keys = {q: ("single", run, q) for q, run in runs.items()}  # group 1
    keys["g"] = ("shared", "haiku", "g")  # group 2 (SPEC 11.1, step 2)
    prompts = {q: f"Grader prompt {q}." for q in keys}
    requests = {keys[q]: grader_request(prompts[q]) for q in keys}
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
    client = fake_batch_client(script, ledger, events)
    budget = Budget(limit_usd=10, ledger=ledger)

    results = grade_all(
        client,
        requests,
        budget,
        sleep=recording_sleep(events),
        clock=FakeClock(),
        rand=lambda: 0.5,
    )

    # The outcomes; failures as the grade rows of SPEC 16 name them.
    expected = {
        "a": ("correct", 1, []),
        "b": ("correct", 2, ["refusal"]),
        "c": ("ungraded", 2, ["schema", "schema"]),
        "d": ("correct", 2, ["max_tokens"]),
        "e": ("ungraded", 2, ["errored", "expired"]),
        "f": ("correct", 2, ["model_mismatch"]),
        "g": ("correct", 1, []),
    }
    assert set(results) == set(keys.values())
    for q, (label, attempts, failures) in expected.items():
        result = results[keys[q]]
        assert result.key == keys[q]
        assert (result.label, result.attempts, list(result.failures)) == (
            label,
            attempts,
            failures,
        ), q
        if label == "correct":
            assert result.reason == "ok", q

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

    # Before each create: a reservation at the batch price for each request, #1 in a
    # first batch and #2 in the retry batch.
    for event, attempt in ((first, 1), (retry, 2), (group2, 1)):
        snapshot = event[3]
        for custom_id in event[2]:
            reserved = lines_of(snapshot, f"{custom_id}#{attempt}", "reserve")
            assert len(reserved) == 1, (custom_id, attempt)
            params = requests[keys[by_id[custom_id]]]
            assert abs(reserved[0]["usd"] - batch_bound_near(params)) <= 0.001

    # Each attempt is reserved once and settled once from its result.
    final = read_ledger(ledger)
    attempts = [f"{ids[q]}#1" for q in "abcdefg"] + [f"{ids[q]}#2" for q in "bcdef"]
    assert sorted(line["key"] for line in final if line["kind"] == "reserve") == sorted(attempts)
    assert sorted(line["key"] for line in final if line["kind"] == "settle") == sorted(attempts)
    settled_from_usage = [f"{ids[q]}#1" for q in "abcdg"] + [f"{ids[q]}#2" for q in "bcdf"]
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


# --- T11.10, T11.12: batches and the budget ---------------------------------------------


def four_requests() -> dict:
    return {key: grader_request("G") for key in FOUR_KEYS}


def one_bound() -> float:
    params = grader_request("G")
    request_bytes = len(json.dumps(params).encode("utf-8"))
    return request_bound_usd(GRADER_MODEL, request_bytes, params["max_tokens"], batch=True)


def test_t11_10_a_batch_waits_for_the_one_in_flight(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ledger = tmp_path / "spend.jsonl"
    ledger.write_text("", encoding="utf-8")
    bound = one_bound()
    events: list = []
    client = fake_batch_client({cid(k): [succeeded()] for k in FOUR_KEYS}, ledger, events)
    budget = Budget(limit_usd=1.5 * (2 * bound), ledger=ledger)

    results = grade_all(
        client,
        four_requests(),
        budget,
        sleep=recording_sleep(events),
        clock=FakeClock(),
        rand=lambda: 0.5,
        batch_size=2,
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
    ledger.write_text("", encoding="utf-8")
    bound = one_bound()
    events: list = []
    client = fake_batch_client({cid(k): [succeeded()] for k in FOUR_KEYS}, ledger, events)
    budget = Budget(limit_usd=0.5 * bound, ledger=ledger)

    results = grade_all(
        client,
        four_requests(),
        budget,
        sleep=recording_sleep(events),
        clock=FakeClock(),
        rand=lambda: 0.5,
        batch_size=2,
    )

    assert creates(events) == []
    assert set(results) == set(FOUR_KEYS)
    for key in FOUR_KEYS:
        assert (results[key].label, list(results[key].failures)) == ("ungraded", ["budget"])


def test_t11_12_a_batch_that_does_not_fit_shrinks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ledger = tmp_path / "spend.jsonl"
    ledger.write_text("", encoding="utf-8")
    bound = one_bound()
    events: list = []
    client = fake_batch_client({cid(k): [succeeded()] for k in FOUR_KEYS}, ledger, events)
    budget = Budget(limit_usd=1.5 * bound, ledger=ledger)

    results = grade_all(
        client,
        four_requests(),
        budget,
        sleep=recording_sleep(events),
        clock=FakeClock(),
        rand=lambda: 0.5,
        batch_size=2,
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
    ledger.write_text("", encoding="utf-8")
    keys = [("single", "nemotron-off" if i % 2 else "haiku-1", f"q{i}") for i in range(10)]
    requests = {key: grader_request(f"Grader prompt {key[2]}.", 32768) for key in keys}
    messages = FakeLiveMessages()
    client = SimpleNamespace(messages=messages)
    budget = Budget(limit_usd=20, ledger=ledger)
    sleeps: list[float] = []

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    results = asyncio.run(
        grade_live(client, requests, budget, clock=FakeClock(), sleep=sleep, rand=lambda: 0.5)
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
    final = read_ledger(ledger)
    expected = sorted(f"{cid(key)}#1" for key in keys)
    assert sorted(line["key"] for line in final if line["kind"] == "reserve") == expected
    assert sorted(line["key"] for line in final if line["kind"] == "settle") == expected
