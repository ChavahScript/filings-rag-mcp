"""The EDGAR live path, a demo that is not evaluated (SPEC 19, 23.1)."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
import os
import random
import re
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import filings
from filings.backoff import call_with_backoff, http_failure, utc_now, utc_text
from filings.files import write_json
from filings.freeze import dev_info
from filings.meta import run_meta
from filings.textnorm import clean_page_text

if TYPE_CHECKING:
    from filings.freeze import GateInfo

log = logging.getLogger(__name__)

USER_AGENT_VARIABLE = "SEC_USER_AGENT"
ACCEPT_ENCODING = "gzip, deflate"
TIMEOUT_S = 30.0
MIN_INTERVAL_S = 0.5  # at most 2 requests per second
MAX_ATTEMPTS = 5  # SPEC 20: EDGAR
STOP_FOR = timedelta(minutes=10)
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# SPEC 19, Date window: no request while the UTC or the New York date is in it.
WINDOW_FIRST = date(2027, 1, 10)
WINDOW_LAST = date(2027, 1, 18)
NEW_YORK = "America/New_York"

# The demo's companies, by CIK, in request order (SPEC 19).
COMPANIES = ((66740, "3M"), (77476, "PepsiCo"), (732712, "Verizon"))
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
DOCUMENT_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{name}"

# Paths from the repository root (SPEC 16, 19).
STOP_FILE = Path("data/edgar/STOP-403")
OUT_DIR = Path("data/edgar")
RESULTS = Path("results/edgar-demo.json")

_DIGITS = re.compile(r"[0-9]+")


def user_agent_from_env(environ: Mapping[str, str] | None = None) -> str:
    """The User-Agent, from SEC_USER_AGENT; ValueError if it is missing or empty."""
    env = os.environ if environ is None else environ
    value = env.get(USER_AGENT_VARIABLE, "")
    if not value.strip():
        raise ValueError(
            f"{USER_AGENT_VARIABLE} is missing or empty: set it in .env and run "
            "uv run --env-file .env python -m filings.edgar fetch (SPEC 19)"
        )
    return value


def check_window(now: datetime) -> None:
    """ValueError while the UTC date or the America/New_York date falls between 2027-01-10
    and 2027-01-18, both included (SPEC 19, Date window)."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError(f"a naive datetime has no time zone: {now!r}")
    for zone, day in (
        ("UTC", now.astimezone(UTC).date()),
        (NEW_YORK, now.astimezone(ZoneInfo(NEW_YORK)).date()),
    ):
        if WINDOW_FIRST <= day <= WINDOW_LAST:
            raise ValueError(
                f"no EDGAR request while the {zone} date is between {WINDOW_FIRST} and "
                f"{WINDOW_LAST}: it is {day} (SPEC 19)"
            )


def decode_body(body: bytes, content_encoding: str | None) -> bytes:
    """The body as sent before its Content-Encoding (SPEC 19, Storage)."""
    if content_encoding is None:
        return body
    encoding = content_encoding.strip().lower()
    if encoding == "gzip":
        return gzip.decompress(body)
    if encoding == "deflate":
        return zlib.decompress(body)
    raise ValueError(f"Content-Encoding {content_encoding!r}: only gzip and deflate are read")


@dataclass(frozen=True)
class Fetched:
    url: str
    body: bytes
    size: int
    sha256: str
    content_encoding: str | None
    fetched_utc: str


class EdgarStopped(RuntimeError):
    """SEC refused a request, or a recent stop marker exists (SPEC 19)."""


class EdgarClient:
    """`.get(url) -> Fetched` and `.now`, the callable `now` it was given (SPEC 19)."""

    def __init__(
        self,
        user_agent: str,
        *,
        stop_file: Path,
        opener=urllib.request.urlopen,
        clock=time.monotonic,
        now=utc_now,
        sleep=time.sleep,
        rand=random.random,
    ) -> None:
        self._user_agent = user_agent  # only ever in a request's header
        self.stop_file = Path(stop_file)
        self.now = now
        self._opener = opener
        self._clock = clock
        self._sleep = sleep
        self._rand = rand
        self._last_start: float | None = None

    def get(self, url: str) -> Fetched:
        """The window, the stop marker, then the request with retries (SPEC 19, steps 1-4)."""
        check_window(self.now())
        self._check_stop_file()
        raw, encoding = call_with_backoff(
            lambda: self._attempt(url),
            max_attempts=MAX_ATTEMPTS,
            classify=http_failure,
            sleep=self._sleep,
            rand=self._rand,
            now=self.now,
        )
        fetched_utc = utc_text(self.now())
        body = decode_body(raw, encoding)
        log.info("fetched %s: %d bytes", url, len(body))
        return Fetched(
            url=url,
            body=body,
            size=len(body),
            sha256=hashlib.sha256(body).hexdigest(),
            content_encoding=encoding,
            fetched_utc=fetched_utc,
        )

    def _check_stop_file(self) -> None:
        """EdgarStopped while the stop marker is less than 10 minutes old."""
        if not self.stop_file.exists():
            return
        lines = self.stop_file.read_text(encoding="utf-8").splitlines()
        first = lines[0].strip() if lines else ""
        try:
            written = datetime.strptime(first, UTC_FORMAT).replace(tzinfo=UTC)
        except ValueError as exc:
            raise EdgarStopped(
                f"{self.stop_file} has no UTC time YYYY-MM-DDTHH:MM:SSZ on its first line"
            ) from exc
        if self.now() - written < STOP_FOR:
            raise EdgarStopped(
                f"SEC refused a request at {first} ({self.stop_file}): no request before "
                f"{utc_text(written + STOP_FOR)} (SPEC 19)"
            )

    def _wait_for_rate(self) -> None:
        """Sleeps until 0.5 s of clock() have passed since the previous start."""
        if self._last_start is not None:
            wait = self._last_start + MIN_INTERVAL_S - self._clock()
            if wait > 0:
                self._sleep(wait)
        self._last_start = self._clock()

    def _attempt(self, url: str) -> tuple[bytes, str | None]:
        """One attempt: the rate, then the opener. A 403 writes the stop marker and raises
        EdgarStopped, which is never retried (SPEC 19, On a 403)."""
        self._wait_for_rate()
        request = urllib.request.Request(
            url, headers={"User-Agent": self._user_agent, "Accept-Encoding": ACCEPT_ENCODING}
        )
        try:
            response = self._opener(request, timeout=TIMEOUT_S)
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                self._write_stop_file(url)
                raise EdgarStopped(
                    f"SEC refused {url} with status 403: wrote {self.stop_file}; no request "
                    "for 10 minutes, and nothing routes around it (SPEC 19)"
                ) from exc
            raise
        try:
            return response.read(), response.headers.get("Content-Encoding")
        finally:
            response.close()

    def _write_stop_file(self, url: str) -> None:
        self.stop_file.parent.mkdir(parents=True, exist_ok=True)
        self.stop_file.write_text(f"{utc_text(self.now())}\n{url}\n", encoding="utf-8")


def _store(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)


def _latest_10k(submissions: bytes, cik: int) -> tuple[str, str]:
    """The accession without dashes and the primary document of the first 10-K of
    `filings.recent`, which lists the newest first (SPEC 19)."""
    obj = json.loads(submissions)
    recent = obj["filings"]["recent"]
    log.info("CIK %d: the submissions JSON names %s", cik, obj.get("name"))
    forms = recent["form"]
    if "10-K" not in forms:
        raise ValueError(f"CIK {cik}: no 10-K in filings.recent of its submissions JSON")
    index = forms.index("10-K")
    accession = recent["accessionNumber"][index].replace("-", "")
    name = recent["primaryDocument"][index]
    if not _DIGITS.fullmatch(accession):
        raise ValueError(f"CIK {cik}: the accession {accession!r} is not digits and dashes")
    if name in ("", ".", "..") or "/" in name or "\\" in name:
        raise ValueError(f"CIK {cik}: the primary document {name!r} is not a file name")
    return accession, name


def fetch_demo(
    client: EdgarClient, out_dir: Path, results: Path, *, gate: GateInfo | None = None
) -> list[Fetched]:
    """The submissions JSON and the latest 10-K of each company, stored under `out_dir`;
    then `results` with the meta and each fetch (SPEC 19, Storage)."""
    out_dir, results = Path(out_dir), Path(results)
    if gate is None:
        gate = dev_info(Path(filings.__file__).resolve().parent.parent)
    started = client.now()
    fetched: list[Fetched] = []
    for cik, company in COMPANIES:
        submissions = client.get(SUBMISSIONS_URL.format(cik=cik))
        _store(out_dir / f"CIK{cik:010d}.json", submissions.body)
        fetched.append(submissions)
        accession, name = _latest_10k(submissions.body, cik)
        document = client.get(DOCUMENT_URL.format(cik=cik, accession=accession, name=name))
        _store(out_dir / str(cik) / accession / name, document.body)
        fetched.append(document)
        log.info("%s: stored the 10-K %s/%s", company, accession, name)
    ended = client.now()
    fetches = [
        {
            "url": item.url,
            "fetched_utc": item.fetched_utc,
            "content_encoding": item.content_encoding,
            "size": item.size,
            "sha256": item.sha256,
        }
        for item in fetched
    ]
    meta = run_meta(["filings.edgar", "fetch"], gate, started, ended)
    write_json(results, {"meta": meta, "fetches": fetches})
    return fetched


def _without(text: str, secret: str) -> str:
    """A message with the user agent taken out, should anything have carried it."""
    return text.replace(secret, f"<{USER_AGENT_VARIABLE}>") if secret else text


def main(
    argv: list[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    opener=urllib.request.urlopen,
    clock=time.monotonic,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
    gate: GateInfo | None = None,
) -> int:
    """`fetch`: 0 when the 6 documents are stored; 2 without a user agent, before any
    request; 1 after EdgarStopped or any other error, logged without the user agent."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.edgar", description="The EDGAR demo (SPEC 19)."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "fetch", help=f"fetch the latest 10-K of 3M, PepsiCo and Verizon into {OUT_DIR}"
    )
    parser.parse_args(argv)

    try:
        user_agent = user_agent_from_env(environ)
    except ValueError as exc:
        log.error("%s", exc)
        return 2
    client = EdgarClient(
        user_agent,
        stop_file=STOP_FILE,
        opener=opener,
        clock=clock,
        now=now,
        sleep=sleep,
        rand=rand,
    )
    try:
        fetched = fetch_demo(client, OUT_DIR, RESULTS, gate=gate)
    except EdgarStopped as exc:
        log.error("EDGAR stopped: %s", _without(str(exc), user_agent))
        return 1
    except Exception as exc:
        log.error("EDGAR fetch failed: %s: %s", type(exc).__name__, _without(str(exc), user_agent))
        return 1
    log.info("stored %d documents; wrote %s", len(fetched), RESULTS)
    return 0


# --- Pages and text of a primary document (SPEC 19, Pages and Text) ----------------------

_VOID = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_HIDDEN = frozenset({"head", "script", "style", "ix:header"})
_LINE_END = frozenset({"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table"})
_CELL_END = frozenset({"td", "th"})
_WHITESPACE = re.compile(r"\s+")


def _style(attrs: list[tuple[str, str | None]]) -> str:
    """The element's style, lowercased with whitespace removed."""
    for name, value in attrs:
        if name == "style":
            return "".join((value or "").split()).lower()
    return ""


class _PageSplitter(HTMLParser):
    """The text of a document, split at its CSS page breaks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pages: list[str] = []
        self.breaks = 0
        self._parts: list[str] = []
        self._open: list[tuple[str, bool, bool]] = []  # (tag, hidden, break after)
        self._hidden = 0  # open elements whose text is left out

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        style = _style(attrs)
        if "page-break-before:always" in style or "break-before:page" in style:
            self._new_page()
        hidden = tag in _HIDDEN or "display:none" in style
        break_after = "page-break-after:always" in style or "break-after:page" in style
        if tag in _VOID:
            self._ended(tag, hidden, break_after)  # a void element ends at once
            return
        self._open.append((tag, hidden, break_after))
        self._hidden += hidden

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID:
            return
        names = [name for name, _, _ in self._open]
        if tag not in names:
            return  # an end tag with no open element
        at = len(names) - 1 - names[::-1].index(tag)
        while len(self._open) > at:
            name, hidden, break_after = self._open.pop()
            self._hidden -= hidden
            self._ended(name, hidden, break_after)

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self._parts.append(_WHITESPACE.sub(" ", data))

    def _ended(self, tag: str, hidden: bool, break_after: bool) -> None:
        if not (hidden or self._hidden):
            if tag in _LINE_END:
                self._parts.append("\n")
            elif tag in _CELL_END:
                self._parts.append(" ")
        if break_after:
            self._new_page()

    def _new_page(self) -> None:
        self.pages.append("".join(self._parts))
        self._parts = []
        self.breaks += 1

    def finish(self) -> list[str]:
        self.close()
        while self._open:
            name, hidden, break_after = self._open.pop()
            self._hidden -= hidden
            self._ended(name, hidden, break_after)
        self.pages.append("".join(self._parts))
        self._parts = []
        return self.pages


def split_html_pages(html: str) -> list[str]:
    """The clean text of each page of an HTML or inline XBRL document, split at its CSS
    page breaks (SPEC 19, Pages and Text; SPEC 3.2). ValueError without a page break."""
    splitter = _PageSplitter()
    splitter.feed(html)
    pages = splitter.finish()
    if splitter.breaks == 0:
        raise ValueError("the document has no page break, so its page numbers would mean nothing")
    return [clean_page_text(page) for page in pages]


if __name__ == "__main__":
    raise SystemExit(main())
