"""The EDGAR live path, a demo that is not evaluated (SPEC 19, 23.1)."""

from __future__ import annotations

import random
import time
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from filings.freeze import GateInfo


def user_agent_from_env(environ: Mapping[str, str] | None = None) -> str:
    raise NotImplementedError


def check_window(now: datetime) -> None:
    raise NotImplementedError


def decode_body(body: bytes, content_encoding: str | None) -> bytes:
    raise NotImplementedError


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
    """`.get(url) -> Fetched` and `.now`, the `now` it was given (SPEC 19)."""

    def __init__(
        self,
        user_agent: str,
        *,
        stop_file: Path,
        opener=urllib.request.urlopen,
        clock=time.monotonic,
        sleep=time.sleep,
        now=None,
        rand=random.random,
    ) -> None:
        raise NotImplementedError

    def get(self, url: str) -> Fetched:
        raise NotImplementedError


def fetch_demo(
    client: EdgarClient, out_dir: Path, results: Path, *, gate: GateInfo | None = None
) -> list[Fetched]:
    raise NotImplementedError


def main(
    argv: list[str] | None = None,
    *,
    environ=None,
    opener=None,
    clock=None,
    sleep=None,
    now=None,
    rand=None,
    gate=None,
) -> int:
    raise NotImplementedError


def split_html_pages(html: str) -> list[str]:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
