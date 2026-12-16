"""The database connection and schema (SPEC 2, 23.1, 23.2)."""

from __future__ import annotations

import os
from collections.abc import Mapping

import psycopg
from psycopg.conninfo import conninfo_to_dict

DEFAULT_DSN = "host=127.0.0.1 port=5435 dbname=filings user=filings"

HOSTS = ("127.0.0.1", "localhost")
PORT = "5435"

# The statements of SPEC 23.2, as SPEC gives them.
SCHEMA_SQL = """\
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    doc_id      text COLLATE "C" PRIMARY KEY,
    corpus      text NOT NULL CHECK (corpus IN ('financebench', 'dev', 'edgar')),
    company     text NOT NULL,
    form        text NOT NULL,
    source_url  text NOT NULL,
    pages       integer NOT NULL CHECK (pages >= 1),
    sha256      text NOT NULL
);

CREATE TABLE IF NOT EXISTS pages (
    doc_id  text COLLATE "C" NOT NULL REFERENCES documents (doc_id),
    page    integer NOT NULL CHECK (page >= 1),
    text    text NOT NULL,
    PRIMARY KEY (doc_id, page)
);

CREATE TABLE IF NOT EXISTS chunks (
    key         text COLLATE "C" PRIMARY KEY,
    doc_id      text COLLATE "C" NOT NULL,
    page        integer NOT NULL,
    idx         integer NOT NULL CHECK (idx >= 0),
    corpus      text NOT NULL,
    company     text NOT NULL,
    start_char  integer NOT NULL,
    end_char    integer NOT NULL,
    n_tokens    integer NOT NULL CHECK (n_tokens BETWEEN 1 AND 384),
    embed_text  text NOT NULL,
    embedding   vector(768) NOT NULL,
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', embed_text)) STORED,
    UNIQUE (doc_id, page, idx),
    FOREIGN KEY (doc_id, page) REFERENCES pages (doc_id, page)
);

CREATE INDEX IF NOT EXISTS chunks_tsv ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_scope ON chunks (corpus, doc_id, page, idx);
"""


def check_dsn(dsn: str, environ: Mapping[str, str] | None = None) -> None:
    """The DSN guard of SPEC 2: four checks, in order; the first that fails raises ValueError.

    Each message starts with the field's name and ": ". libpq would use `hostaddr` or
    `service`, from the DSN or the environment, to pick the server.
    """
    env = os.environ if environ is None else environ
    params = conninfo_to_dict(dsn)
    host = params.get("host")
    if host not in HOSTS:
        raise ValueError(
            f"host: must be exactly 127.0.0.1 or localhost, one host and not a socket path;"
            f" the DSN gives {host!r}"
        )
    port = params.get("port")
    if port != PORT:
        raise ValueError(f"port: must be exactly {PORT}; the DSN gives {port!r}")
    if "hostaddr" in params or "PGHOSTADDR" in env:
        raise ValueError("hostaddr: must not be set, in the DSN or as PGHOSTADDR")
    if "service" in params or "PGSERVICE" in env:
        raise ValueError("service: must not be set, in the DSN or as PGSERVICE")


def connect(dsn: str | None = None, read_only: bool = False):
    """A `psycopg.Connection` to `dsn`, FILINGS_DSN or DEFAULT_DSN, once `check_dsn` passed it.

    With `read_only`, the session is read-only: `SET default_transaction_read_only = on`
    at connect, committed, so that every later transaction of the session is read-only
    (SPEC 8).
    """
    if dsn is None:
        dsn = os.environ.get("FILINGS_DSN") or DEFAULT_DSN
    check_dsn(dsn)
    conn = psycopg.connect(dsn)
    if read_only:
        try:
            conn.execute("SET default_transaction_read_only = on")
            conn.commit()
        except BaseException:
            conn.close()
            raise
    return conn


def create_schema(conn) -> None:
    """Runs the statements of SPEC 23.2 in one transaction; a second run changes nothing.

    On an idle connection the transaction is committed here; inside a transaction that the
    caller opened, it is a savepoint of that transaction.
    """
    with conn.transaction():
        conn.execute(SCHEMA_SQL)
