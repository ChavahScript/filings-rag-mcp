"""Section 19: the EDGAR client (TESTING T19.1 to T19.9; SPEC 19, 23.1).

Every request goes to an injected fake opener; T19.8 (the network guard) is in
tests/test_network_guard.py. The fixtures are those of TESTING section 19. Every client
and every call of main gets a fake clock, sleep, now and rand (SPEC 23: time, sleep and
jitter), and messages are read as log records (SPEC 23: messages).
"""

from __future__ import annotations

import functools
import gzip
import hashlib
import json
import logging
import urllib.error
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import Message
from pathlib import Path

import pytest
from testsupport import TESTING, code_blocks, doc_section, exit_status

from filings import edgar
from filings.edgar import EdgarClient, EdgarStopped, check_window, fetch_demo, split_html_pages
from filings.freeze import GateInfo

USER_AGENT = "Test Agent test@example.com"  # the value TESTING T19.2 gives
NOW = datetime(2027, 2, 1, 12, 0, 0, tzinfo=UTC)
GATE = GateInfo(None, "e" * 40, None, ())
CIKS = (66740, 77476, 732712)  # 3M, PepsiCo and Verizon (SPEC 19)
PAGE = b"<html>a</html>"  # T19.9: 14 bytes
URL = "https://www.sec.gov/Archives/x.htm"

# The keys of SPEC 16's first table: the meta of a results file.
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


def submissions_url(cik: int) -> str:
    return f"https://data.sec.gov/submissions/CIK{cik:010d}.json"


def document_url(cik: int) -> str:
    """The latest 10-K of the submissions fixture: accession 0000000001-25-000001, k.htm."""
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/000000000125000001/k.htm"


def submissions_fixture(cik: int) -> bytes:
    """T19.2's submissions fixture, with <cik> the company's CIK as a string."""
    block = code_blocks(doc_section(TESTING, "19"), "json")[0]
    return block.replace("<cik>", str(cik)).encode("utf-8")


def html_fixture() -> str:
    """T19.7's HTML fixture."""
    return code_blocks(doc_section(TESTING, "19"), "html")[0]


# --- Fakes -------------------------------------------------------------------------------


class FakeClock:
    """A monotonic clock that only the fake sleep and the fake opener move."""

    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


class FakeResponse:
    def __init__(self, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.status = 200
        self.headers = Message()
        for name, value in (headers or {}).items():
            self.headers[name] = value
        self._body = body
        self.closed = False

    def read(self) -> bytes:
        return self._body

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


@dataclass
class Call:
    url: str
    user_agent: str | None
    accept_encoding: str | None
    time: float


class FakeOpener:
    """Records each call, with the fake clock's time, and advances the clock by 0.1 s."""

    def __init__(self, clock: FakeClock, respond) -> None:
        self.clock = clock
        self.respond = respond
        self.calls: list[Call] = []

    def __call__(self, request, timeout=None):
        self.calls.append(
            Call(
                request.full_url,
                request.get_header("User-agent"),
                request.get_header("Accept-encoding"),
                self.clock.t,
            )
        )
        self.clock.t += 0.1
        return self.respond(request.full_url, len(self.calls))


def http_error(url: str, code: int, headers: dict[str, str] | None = None):
    message = Message()
    for name, value in (headers or {}).items():
        message[name] = value
    return urllib.error.HTTPError(url, code, "status", message, None)


def make_client(stop_file: Path, clock: FakeClock, opener, now=lambda: NOW) -> EdgarClient:
    return EdgarClient(
        USER_AGENT,
        stop_file=stop_file,
        opener=opener,
        clock=clock.clock,
        sleep=clock.sleep,
        now=now,
        rand=lambda: 0.5,
    )


def demo_responder(document_body: bytes, document_headers: dict[str, str] | None = None):
    """Submissions fixture for each submissions URL, the document for each Archives URL."""
    submissions = {submissions_url(cik): cik for cik in CIKS}

    def respond(url: str, n: int):
        if url in submissions:
            return FakeResponse(submissions_fixture(submissions[url]))
        if url.startswith("https://www.sec.gov/Archives/"):
            return FakeResponse(document_body, document_headers)
        raise http_error(url, 404)

    return respond


# --- T19.1 -------------------------------------------------------------------------------


@pytest.mark.parametrize("environ", [{}, {"SEC_USER_AGENT": ""}], ids=["missing", "empty"])
def test_t19_1_no_user_agent(tmp_path, monkeypatch, caplog, environ):
    """T19.1: main returns 2 after an ERROR record naming SEC_USER_AGENT, before any request."""
    monkeypatch.chdir(tmp_path)
    caplog.set_level(logging.DEBUG)
    clock = FakeClock()
    opener = FakeOpener(clock, demo_responder(PAGE))
    main = functools.partial(
        edgar.main,
        environ=environ,
        opener=opener,
        clock=clock.clock,
        sleep=clock.sleep,
        now=lambda: NOW,
        rand=lambda: 0.5,
        gate=GATE,
    )
    assert exit_status(main, ["fetch"]) == 2
    errors = [
        record.getMessage()
        for record in caplog.records
        if record.name == "filings.edgar" and record.levelno == logging.ERROR
    ]
    assert any("SEC_USER_AGENT" in message for message in errors), errors
    assert opener.calls == []


@pytest.mark.parametrize("environ", [{}, {"SEC_USER_AGENT": ""}], ids=["missing", "empty"])
def test_t19_1_user_agent_from_env(environ):
    """T19.1: a missing and an empty SEC_USER_AGENT each raise ValueError (SPEC 23.1)."""
    with pytest.raises(ValueError):
        edgar.user_agent_from_env(environ)


# --- T19.2 -------------------------------------------------------------------------------


def test_t19_2_fetch(tmp_path, monkeypatch, capsys, caplog):
    """T19.2: 6 requests in order, the user agent only in the requests, and the meta.

    The temporary folder has no data/ or results/ folder: the command makes them.
    """
    monkeypatch.chdir(tmp_path)
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "results").exists()
    caplog.set_level(logging.DEBUG)
    clock = FakeClock()
    opener = FakeOpener(clock, demo_responder(html_fixture().encode("utf-8")))
    main = functools.partial(
        edgar.main,
        environ={"SEC_USER_AGENT": USER_AGENT},
        opener=opener,
        clock=clock.clock,
        sleep=clock.sleep,
        now=lambda: NOW,
        rand=lambda: 0.5,
        gate=GATE,
    )
    assert exit_status(main, ["fetch"]) == 0

    expected = [url for cik in CIKS for url in (submissions_url(cik), document_url(cik))]
    assert [call.url for call in opener.calls] == expected
    for call in opener.calls:
        assert call.user_agent == USER_AGENT
        assert call.accept_encoding == "gzip, deflate"

    captured = capsys.readouterr()
    texts = [captured.out, captured.err, caplog.text]
    texts += [record.getMessage() for record in caplog.records]
    for text in texts:
        assert USER_AGENT not in text
        assert "test@example.com" not in text
    for path in sorted(tmp_path.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            assert USER_AGENT.encode() not in data, path.relative_to(tmp_path).as_posix()
            assert b"test@example.com" not in data, path.relative_to(tmp_path).as_posix()

    demo = json.loads((tmp_path / "results" / "edgar-demo.json").read_text(encoding="utf-8"))
    meta = demo["meta"]
    assert set(meta) == META_KEYS
    assert meta["command"] == ["filings.edgar", "fetch"]
    assert meta["head"] == "e" * 40
    assert meta["freeze_commit"] is None
    assert [fetch["url"] for fetch in demo["fetches"]] == expected


# --- T19.3 -------------------------------------------------------------------------------


def test_t19_3_rate(tmp_path):
    """T19.3: at least 0.5 s between the starts of two requests (SPEC 19, Rate)."""
    clock = FakeClock()
    opener = FakeOpener(clock, lambda url, n: FakeResponse(b"x"))
    client = make_client(tmp_path / "STOP-403", clock, opener)
    for i in range(5):
        client.get(f"https://www.sec.gov/Archives/edgar/data/1/{i}/a.htm")
    times = [call.time for call in opener.calls]
    assert len(times) == 5
    for time, expected in zip(times, [0.0, 0.5, 1.0, 1.5, 2.0], strict=True):
        assert abs(time - expected) <= 1e-9
    assert len(clock.sleeps) == 4
    for seconds in clock.sleeps:
        assert abs(seconds - 0.4) <= 1e-9


# --- T19.4 -------------------------------------------------------------------------------


def test_t19_4_a_403_stops_every_client(tmp_path):
    """T19.4: a 403 writes the marker, in a folder the client makes, and stops; for 10
    minutes no client sends (SPEC 19, On a 403)."""
    stop_file = tmp_path / "data" / "edgar" / "STOP-403"
    assert not stop_file.parent.exists()
    clock = FakeClock()
    current = [NOW]
    first_url = "https://www.sec.gov/Archives/edgar/data/1/1/a.htm"
    other_url = "https://www.sec.gov/Archives/edgar/data/2/2/b.htm"

    def respond(url: str, n: int):
        if n == 1:
            raise http_error(url, 403)
        return FakeResponse(b"ok")

    opener = FakeOpener(clock, respond)
    first = make_client(stop_file, clock, opener, now=lambda: current[0])
    with pytest.raises(EdgarStopped):
        first.get(first_url)
    assert len(opener.calls) == 1
    assert clock.sleeps == []
    lines = stop_file.read_text(encoding="utf-8").splitlines()
    assert lines[:2] == ["2027-02-01T12:00:00Z", first_url]

    second = make_client(stop_file, clock, opener, now=lambda: current[0])
    current[0] = datetime(2027, 2, 1, 12, 9, 59, tzinfo=UTC)
    for client in (first, second):
        with pytest.raises(EdgarStopped):
            client.get(other_url)
    assert len(opener.calls) == 1

    current[0] = datetime(2027, 2, 1, 12, 10, 0, tzinfo=UTC)
    for client in (first, second):
        assert client.get(other_url).body == b"ok"
    assert len(opener.calls) == 3


# --- T19.5 -------------------------------------------------------------------------------


def test_t19_5_429_honours_retry_after(tmp_path):
    """T19.5: a 429 with Retry-After: 3, then 200: sleeps exactly [3.0], two calls."""
    clock = FakeClock()

    def respond(url: str, n: int):
        if n == 1:
            raise http_error(url, 429, {"Retry-After": "3"})
        return FakeResponse(b"body after 429")

    opener = FakeOpener(clock, respond)
    fetched = make_client(tmp_path / "STOP-403", clock, opener).get(URL)
    assert clock.sleeps == [3.0]
    assert len(opener.calls) == 2
    assert fetched.body == b"body after 429"


def test_t19_5_500_is_retried(tmp_path):
    """T19.5: a 500, then 200: sleeps [0.5] (retry_delay(0, 0.5)), two calls."""
    clock = FakeClock()

    def respond(url: str, n: int):
        if n == 1:
            raise http_error(url, 500)
        return FakeResponse(b"body after 500")

    opener = FakeOpener(clock, respond)
    fetched = make_client(tmp_path / "STOP-403", clock, opener).get(URL)
    assert clock.sleeps == [0.5]
    assert len(opener.calls) == 2
    assert fetched.body == b"body after 500"


def test_t19_5_404_is_not_retried(tmp_path):
    """T19.5: a 404 raises its HTTPError after one call, with no sleep."""
    clock = FakeClock()

    def respond(url: str, n: int):
        raise http_error(url, 404)

    opener = FakeOpener(clock, respond)
    client = make_client(tmp_path / "STOP-403", clock, opener)
    with pytest.raises(urllib.error.HTTPError) as info:
        client.get(URL)
    assert info.value.code == 404
    assert len(opener.calls) == 1
    assert clock.sleeps == []


# --- T19.6 -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("instant", "allowed"),
    [
        (datetime(2027, 1, 9, 23, 59, 59, tzinfo=UTC), True),
        (datetime(2027, 1, 10, 0, 0, 0, tzinfo=UTC), False),
        (datetime(2027, 1, 10, 4, 59, 59, tzinfo=UTC), False),
        (datetime(2027, 1, 19, 0, 0, 0, tzinfo=UTC), False),
        (datetime(2027, 1, 19, 4, 59, 59, tzinfo=UTC), False),
        (datetime(2027, 1, 19, 5, 0, 0, tzinfo=UTC), True),
    ],
)
def test_t19_6_check_window(instant, allowed):
    """T19.6: the date window, in UTC and in New York (SPEC 19)."""
    if allowed:
        assert check_window(instant) is None
    else:
        with pytest.raises(ValueError):
            check_window(instant)


# --- T19.7 -------------------------------------------------------------------------------


def test_t19_7_split_html_pages():
    """T19.7: the fixture splits into three pages of clean text (SPEC 19, Pages and Text)."""
    assert split_html_pages(html_fixture()) == [
        "Page one text.",
        "Page two text.\na b",
        "Page three.",
    ]


def test_t19_7_no_page_break_raises():
    """T19.7: a document with no page break raises ValueError (SPEC 19, Pages)."""
    with pytest.raises(ValueError):
        split_html_pages("<html><body><p>One page only.</p></body></html>")


BREAK = '<hr style="page-break-after: always"/>'

# T19.7: the three more documents, each with the pages that split_html_pages gives.
T19_7_DOCUMENTS = [
    # The two no-break spaces are one run of \s, and so are the em space and the tab: each
    # run becomes one space (SPEC 19, Text).
    ("<p>A&nbsp;&nbsp;B&emsp;\tC</p>" + BREAK + "<p>D</p>", ["A B C", "D"]),
    # A break inside a hidden element counts; the element's text is left out (SPEC 19).
    ('<p>A</p><div style="display:none">hidden' + BREAK + "</div><p>B</p>", ["A", "B"]),
    # Four breaks make five pages: the empty first, middle and last pages are kept.
    (BREAK + "<p>A</p>" + BREAK + BREAK + "<p>B</p>" + BREAK, ["", "A", "", "B", ""]),
]


@pytest.mark.parametrize(
    ("html", "pages"),
    T19_7_DOCUMENTS,
    ids=["runs-of-whitespace", "break-in-a-hidden-element", "empty-pages"],
)
def test_t19_7_three_more_documents(html, pages):
    """T19.7: the three documents after the fixture (SPEC 19, Pages and Text; SPEC 3.2)."""
    assert split_html_pages(html) == pages


# --- T19.9 -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("encoding", "compress"),
    [("gzip", gzip.compress), ("deflate", zlib.compress)],
)
def test_t19_9_decompressed_body(tmp_path, encoding, compress):
    """T19.9: the body is decompressed, then measured and hashed: sha256 is the lowercase
    hex digest of the 14 decompressed bytes (SPEC 19, Storage)."""
    clock = FakeClock()
    opener = FakeOpener(
        clock, lambda url, n: FakeResponse(compress(PAGE), {"Content-Encoding": encoding})
    )
    fetched = make_client(tmp_path / "STOP-403", clock, opener).get(URL)
    assert fetched.body == PAGE
    assert fetched.size == 14
    assert fetched.sha256 == hashlib.sha256(PAGE).hexdigest()
    assert fetched.content_encoding == encoding


def test_t19_9_brotli_raises(tmp_path):
    """T19.9: any encoding but gzip and deflate is an error: br raises ValueError."""
    clock = FakeClock()
    opener = FakeOpener(
        clock, lambda url, n: FakeResponse(b"\x0b\x02\x80", {"Content-Encoding": "br"})
    )
    client = make_client(tmp_path / "STOP-403", clock, opener)
    with pytest.raises(ValueError):
        client.get(URL)


def test_t19_9_fetch_demo_stores_the_decompressed_body(tmp_path, monkeypatch):
    """T19.9: fetch_demo stores the 14 bytes and records their size, SHA-256 and encoding.

    Neither out_dir nor the folder of results exists beforehand: fetch_demo makes them.
    """
    monkeypatch.chdir(tmp_path)
    clock = FakeClock()
    opener = FakeOpener(clock, demo_responder(gzip.compress(PAGE), {"Content-Encoding": "gzip"}))
    client = make_client(tmp_path / "STOP-403", clock, opener)
    out_dir = tmp_path / "data" / "edgar"
    results = tmp_path / "results" / "edgar-demo.json"
    assert not out_dir.exists()
    assert not results.parent.exists()
    fetch_demo(client, out_dir, results, gate=GATE)

    digest = hashlib.sha256(PAGE).hexdigest()
    entries = {
        entry["url"]: entry for entry in json.loads(results.read_text(encoding="utf-8"))["fetches"]
    }
    for cik in CIKS:
        stored = out_dir / str(cik) / "000000000125000001" / "k.htm"
        assert stored.read_bytes() == PAGE
        entry = entries[document_url(cik)]
        assert entry["size"] == 14
        assert entry["sha256"] == digest
        assert entry["content_encoding"] == "gzip"
