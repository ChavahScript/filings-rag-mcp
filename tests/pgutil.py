"""Helpers for the db tests (TESTING, "Databases"). No test is defined here.

They reach only the project's PostgreSQL at 127.0.0.1:5435 (SPEC 2), and never another
port, and use only these databases:

- toy rows (T2.4, T4.8, T6.1 to T6.4, T7.5, T7.7, T8.2, T8.6 and T8.9): each test makes
  its own database, `filings_test_` and 12 random hex digits, from a connection to the
  database `filings`; its tables come from the `sql` block of SPEC 23.2, read from SPEC
  itself; it is dropped `WITH (FORCE)` however the test ends, and the tables of `filings`
  are never read or written;
- the development corpus (T4.10, T7.6, T7.8 and T8.4): a read-only connection to
  FILINGS_DSN, or else the default DSN, skipped unless each of the six development
  documents of SPEC 21 has chunks in corpus `dev` there.
"""

from __future__ import annotations

import contextlib
import os
import uuid
from collections.abc import Callable, Iterator, Sequence

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from testsupport import spec_block

HOST = "127.0.0.1"
PORT = "5435"
ADMIN_DSN = f"host={HOST} port={PORT} dbname=filings user=filings"
DIM = 768

# The development documents of SPEC 21.
DEV_DOC_IDS = (
    "APPLE_2022_10K",
    "MCDONALDS_2022_10K",
    "ORACLE_2023_10K",
    "SALESFORCE_2023_10K",
    "EBAY_2023Q2_10Q",
    "INTEL_2023Q1_EARNINGS",
)

# The five queries of T7.6, T7.8 and T8.4, made up for the tests, as TESTING section 7
# lists them.
DEV_QUERIES = (
    "What was total revenue for the fiscal year?",
    "How much cash and cash equivalents did the company hold at the end of the period?",
    "What are the main risks the company describes?",
    "How many employees does the company have?",
    "What did the company spend on research and development?",
)


def _checked(dsn: str) -> str:
    params = conninfo_to_dict(dsn)
    host_ok = params.get("host") in ("127.0.0.1", "localhost")
    if not host_ok or params.get("port") != PORT or "hostaddr" in params or "service" in params:
        raise RuntimeError("the db tests reach only PostgreSQL at 127.0.0.1:5435")
    return dsn


def database_dsn(dbname: str) -> str:
    return make_conninfo(host=HOST, port=PORT, dbname=dbname, user="filings")


@contextlib.contextmanager
def temp_database() -> Iterator[str]:
    """An empty database with a unique name; yields its DSN, then drops it."""
    name = f"filings_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(_checked(ADMIN_DSN), autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        yield database_dsn(name)
    finally:
        with psycopg.connect(_checked(ADMIN_DSN), autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


def create_spec_schema(dsn: str) -> None:
    """Runs the statements of SPEC 23.2, as SPEC gives them, in one transaction."""
    with psycopg.connect(_checked(dsn)) as conn:
        conn.execute(spec_block("23.2", "sql"))


@contextlib.contextmanager
def toy_database() -> Iterator[str]:
    """A temporary database with the tables of SPEC 23.2 and no rows."""
    with temp_database() as dsn:
        create_spec_schema(dsn)
        yield dsn


def read_only_connector(dsn: str) -> Callable[[], psycopg.Connection]:
    """A Deps.connect for the tests: a new read-only session at each call (SPEC 8)."""
    _checked(dsn)

    def connect() -> psycopg.Connection:
        return psycopg.connect(dsn, options="-c default_transaction_read_only=on")

    return connect


def unit_vector(i: int) -> list[float]:
    v = [0.0] * DIM
    v[i] = 1.0
    return v


def vector_text(v: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in v) + "]"


def add_document(
    conn: psycopg.Connection,
    doc_id: str,
    *,
    corpus: str,
    company: str,
    form: str,
    source_url: str,
    pages: Sequence[str],
) -> None:
    """A row of documents and one row of pages per page text, pages counted from 1."""
    conn.execute(
        "INSERT INTO documents (doc_id, corpus, company, form, source_url, pages, sha256)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (doc_id, corpus, company, form, source_url, len(pages), "0" * 64),
    )
    for number, text in enumerate(pages, start=1):
        conn.execute(
            "INSERT INTO pages (doc_id, page, text) VALUES (%s, %s, %s)", (doc_id, number, text)
        )


def add_chunk(
    conn: psycopg.Connection,
    doc_id: str,
    page: int,
    idx: int,
    *,
    corpus: str,
    company: str,
    embed_text: str,
    embedding: Sequence[float],
    start_char: int = 0,
    end_char: int | None = None,
    n_tokens: int = 1,
) -> str:
    """A row of chunks, keyed `<doc_id>:p<page>:c<index>` (SPEC 4); returns the key."""
    key = f"{doc_id}:p{page}:c{idx}"
    conn.execute(
        "INSERT INTO chunks (key, doc_id, page, idx, corpus, company, start_char, end_char,"
        " n_tokens, embed_text, embedding)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector)",
        (
            key,
            doc_id,
            page,
            idx,
            corpus,
            company,
            start_char,
            len(embed_text) if end_char is None else end_char,
            n_tokens,
            embed_text,
            vector_text(embedding),
        ),
    )
    return key


def corpus_dsn() -> str:
    """The database of the ingested corpora: FILINGS_DSN, or else the default DSN (SPEC 2).

    The tests open it only through read_only_connector.
    """
    return _checked(os.environ.get("FILINGS_DSN") or ADMIN_DSN)


def require_dev_corpus(dsn: str) -> None:
    """Skips the test unless the six development documents have chunks in the database."""
    try:
        with read_only_connector(dsn)() as conn:
            rows = conn.execute(
                "SELECT DISTINCT doc_id FROM chunks WHERE corpus = 'dev'"
            ).fetchall()
    except psycopg.errors.UndefinedTable:
        pytest.skip("the database has no chunks table: ingest the development corpus (SPEC 16)")
    missing = sorted(set(DEV_DOC_IDS) - {row[0] for row in rows})
    if missing:
        pytest.skip(f"the development corpus is not ingested: no chunks for {missing}")
