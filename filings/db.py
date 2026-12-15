"""The database connection and schema (SPEC 2, 23.1, 23.2)."""

from __future__ import annotations

from collections.abc import Mapping

DEFAULT_DSN = "host=127.0.0.1 port=5435 dbname=filings user=filings"


def check_dsn(dsn: str, environ: Mapping[str, str] | None = None) -> None:
    raise NotImplementedError


def connect(dsn: str | None = None, read_only: bool = False):
    raise NotImplementedError


def create_schema(conn) -> None:
    raise NotImplementedError
