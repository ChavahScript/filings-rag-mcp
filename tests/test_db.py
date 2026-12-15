"""TESTING section 2: machines, services and ports (SPEC 2, 23.1, 23.2)."""

from __future__ import annotations

import re
import shlex

import pgutil
import psycopg
import pytest
from testsupport import expect_error

from filings import db

SPEC_DEFAULT_DSN = "host=127.0.0.1 port=5435 dbname=filings user=filings"

# --- T2.1: check_dsn ----------------------------------------------------------------

ACCEPTED = [
    "host=127.0.0.1 port=5435 dbname=filings user=filings",
    "host=localhost port=5435 dbname=filings user=filings",
    "postgresql://filings@127.0.0.1:5435/filings",
]

# (DSN, environment, the field the message must name; None where TESTING says only
# "refused"). The field is matched without regard to case, so "hostaddr" also matches
# a message that names PGHOSTADDR.
REFUSED = [
    ("host=127.0.0.1 port=5432 dbname=filings user=filings", {}, "port"),
    ("postgresql://filings@127.0.0.1/filings", {}, "port"),
    ("host=10.0.0.5 port=5435 dbname=filings user=filings", {}, "host"),
    ("dbname=filings user=filings", {}, "host"),
    ("host=/tmp port=5435 dbname=filings", {}, "host"),
    ("host=127.0.0.1,localhost port=5435,5435 dbname=filings", {}, "host"),
    ("host=localhost hostaddr=10.0.0.5 port=5435 dbname=filings", {}, "hostaddr"),
    ("service=filings", {}, None),
    (SPEC_DEFAULT_DSN, {"PGHOSTADDR": "10.0.0.5"}, "hostaddr"),
    (SPEC_DEFAULT_DSN, {"PGSERVICE": "filings"}, "service"),
]


def test_t2_1_default_dsn_is_specs():
    """SPEC 2 and 23.1: the default DSN that T2.1's last two rows use."""
    assert db.DEFAULT_DSN == SPEC_DEFAULT_DSN


@pytest.mark.parametrize("dsn", ACCEPTED)
def test_t2_1_check_dsn_accepts(dsn):
    """T2.1 (SPEC 2): accepted DSNs, with an empty environment."""
    assert db.check_dsn(dsn, environ={}) is None


@pytest.mark.parametrize(("dsn", "environ", "field"), REFUSED)
def test_t2_1_check_dsn_refuses(dsn, environ, field):
    """T2.1 (SPEC 2): refused DSNs raise ValueError, naming the field."""
    with pytest.raises(ValueError) as info:
        db.check_dsn(dsn, environ=dict(environ))
    message = str(info.value).lower()
    if field is None:
        # `service=filings` has no host, no port and a service: any of the three fails.
        assert any(name in message for name in ("host", "port", "service")), message
    else:
        assert field in message, message


# --- T2.2: connect calls check_dsn first ----------------------------------------------

REFUSED_SOCKET_DSN = "host=/tmp port=5435 dbname=filings"  # refused: a socket path


@pytest.mark.parametrize("via", ["argument", "FILINGS_DSN"])
def test_t2_2_connect_refuses_before_psycopg_connect(monkeypatch, via):
    """T2.2 (SPEC 2, 23.1): a refused DSN raises, and the fake psycopg.connect is never called."""
    calls = []

    def fake_connect(*args, **kwargs):
        calls.append((args, kwargs))
        return object()

    monkeypatch.setattr(psycopg, "connect", fake_connect)
    monkeypatch.setattr(
        psycopg.Connection, "connect", classmethod(lambda cls, *a, **k: fake_connect(*a, **k))
    )
    for name in ("PGHOSTADDR", "PGSERVICE", "FILINGS_DSN"):
        monkeypatch.delenv(name, raising=False)

    if via == "argument":
        expect_error(db.connect, REFUSED_SOCKET_DSN)
    else:
        monkeypatch.setenv("FILINGS_DSN", REFUSED_SOCKET_DSN)
        expect_error(db.connect)
    assert calls == []


# --- T2.3: scripts/db.sh ----------------------------------------------------------------

CONTAINER = "filings-rag-pg"
VOLUME = "filings-rag-pgdata"
PUBLISH = "127.0.0.1:5435:5432"
IMAGE = re.compile(r"pgvector/pgvector:pg17@sha256:[0-9a-f]{64}")

_ASSIGN = re.compile(
    r"^\s*(?:export\s+|readonly\s+|local\s+|declare\s+-\w+\s+)?([A-Za-z_]\w*)=(\S*)\s*(?:#.*)?$"
)
# docker subcommands whose first positional argument is a container
_CONTAINER_COMMANDS = {
    "start",
    "stop",
    "restart",
    "kill",
    "inspect",
    "logs",
    "exec",
    "port",
    "pause",
    "unpause",
    "wait",
    "top",
    "update",
}
# options of those subcommands that take a value in the next word
_VALUE_OPTIONS = {
    "-f",
    "--format",
    "-t",
    "--time",
    "-s",
    "--signal",
    "-u",
    "--user",
    "-w",
    "--workdir",
    "-e",
    "--env",
    "--env-file",
    "-n",
    "--tail",
    "--since",
    "--until",
    "--type",
    "--detach-keys",
}


def _expand(text: str) -> str:
    """Expands the script's simple variables (NAME=value) where they are used."""
    env: dict[str, str] = {}
    for line in text.splitlines():
        match = _ASSIGN.match(line)
        if match:
            value = match.group(2)
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            env[match.group(1)] = value

    def braced(m: re.Match) -> str:
        if m.group(1) in env:
            return env[m.group(1)]
        return m.group(2) if m.group(2) is not None else m.group(0)

    for _ in range(5):
        text = re.sub(r"\$\{([A-Za-z_]\w*)(?::?-([^}]*))?\}", braced, text)
        text = re.sub(r"\$([A-Za-z_]\w*)", lambda m: env.get(m.group(1), m.group(0)), text)
    return text


def _docker_commands(text: str) -> list[list[str]]:
    """The words of each docker command, after `docker`, one list per command."""
    commands = []
    for line in text.replace("\\\n", " ").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for part in re.split(r"&&|\|\||;|\||\$\(|`", stripped):
            try:
                words = shlex.split(part, comments=True)
            except ValueError:
                words = part.split()
            # drop redirections, such as >/dev/null and 2>&1
            words = [w.rstrip(")") for w in words if not re.match(r"^(\d*[<>]|&>)", w)]
            if "docker" in words:
                commands.append(words[words.index("docker") + 1 :])
    return commands


def _option_values(words: list[str], names: tuple[str, ...]) -> list[str]:
    values = []
    for i, word in enumerate(words):
        for name in names:
            if word == name and i + 1 < len(words):
                values.append(words[i + 1])
            elif name.startswith("--") and word.startswith(name + "="):
                values.append(word[len(name) + 1 :])
    return values


def test_t2_3_db_script(repo_root):
    """T2.3 (SPEC 2): scripts/db.sh publishes, names and pins only what SPEC 2 allows."""
    raw = (repo_root / "scripts" / "db.sh").read_text(encoding="utf-8")

    for forbidden in ("docker rm", "docker volume rm", "prune", "--force"):
        assert forbidden not in raw, forbidden

    commands = _docker_commands(_expand(raw))
    runs = []
    for words in commands:
        if words[:1] in (["run"], ["create"]) or words[:2] in (
            ["container", "run"],
            ["container", "create"],
        ):
            runs.append(words)
    assert runs, "no docker run or docker create command"

    for words in runs:
        publish = _option_values(words, ("-p", "--publish"))
        assert publish, words
        assert all(value == PUBLISH for value in publish), publish
        assert "-P" not in words and "--publish-all" not in words, words
        networks = _option_values(words, ("--network", "--net"))
        assert "host" not in networks, networks

        assert _option_values(words, ("--name",)) == [CONTAINER], words
        volumes = _option_values(words, ("-v", "--volume"))
        mounts = _option_values(words, ("--mount",))
        assert volumes or mounts, words
        assert all(value.split(":")[0] == VOLUME for value in volumes), volumes
        for mount in mounts:
            fields = dict(item.split("=", 1) for item in mount.split(",") if "=" in item)
            assert fields.get("source", fields.get("src")) == VOLUME, mount

    images = [w for words in commands for w in words if "pgvector/pgvector" in w]
    assert images, "no pgvector image"
    assert all(IMAGE.fullmatch(w) for w in images), images

    for words in commands:
        sub = words[1:] if words[:1] == ["container"] else words
        if sub[:1] == ["volume"]:
            names = [w for w in sub[2:] if not w.startswith("-")]
            assert all(name == VOLUME for name in names), words
        elif sub[:1] and sub[0] in _CONTAINER_COMMANDS:
            rest, positional = sub[1:], None
            i = 0
            while i < len(rest):
                if rest[i] in _VALUE_OPTIONS:
                    i += 2
                elif rest[i].startswith("-"):
                    i += 1
                else:
                    positional = rest[i]
                    break
            assert positional == CONTAINER, words
        for value in _option_values(words, ("--filter", "-f")):
            if value.startswith("name="):
                assert value[len("name=") :].strip("^$/") == CONTAINER, value
            if value.startswith("volume="):
                assert value[len("volume=") :] == VOLUME, value


# --- T2.4: create_schema ---------------------------------------------------------------

_NOT_NULL_NAME = re.compile(r"^\d+_\d+_(\d+)_not_null$")

_SNAPSHOT_QUERIES = {
    "extensions": "SELECT extname FROM pg_extension ORDER BY 1",
    "tables": (
        "SELECT table_name, table_type FROM information_schema.tables"
        " WHERE table_schema = 'public' ORDER BY 1"
    ),
    "columns": (
        "SELECT table_name, column_name, ordinal_position, data_type, udt_name, is_nullable,"
        " column_default, is_generated, generation_expression, collation_name"
        " FROM information_schema.columns WHERE table_schema = 'public' ORDER BY 1, 3"
    ),
    "column_types": (
        "SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull"
        " FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid"
        " JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relkind = 'r' AND a.attnum > 0"
        " AND NOT a.attisdropped ORDER BY 1, a.attnum"
    ),
    "constraints": (
        "SELECT table_name, constraint_name, constraint_type"
        " FROM information_schema.table_constraints WHERE table_schema = 'public'"
    ),
    "checks": (
        "SELECT constraint_name, check_clause FROM information_schema.check_constraints"
        " WHERE constraint_schema = 'public'"
    ),
    "key_columns": (
        "SELECT table_name, constraint_name, column_name, ordinal_position,"
        " position_in_unique_constraint FROM information_schema.key_column_usage"
        " WHERE table_schema = 'public'"
    ),
    "references": (
        "SELECT constraint_name, unique_constraint_name, match_option, update_rule, delete_rule"
        " FROM information_schema.referential_constraints WHERE constraint_schema = 'public'"
    ),
    "indexes": (
        "SELECT tablename, indexname, indexdef FROM pg_indexes"
        " WHERE schemaname = 'public' ORDER BY 1, 2"
    ),
}


def _normal(value):
    """NOT NULL constraints are named after table OIDs, which differ between databases."""
    if isinstance(value, str):
        match = _NOT_NULL_NAME.match(value)
        if match:
            return f"<not null, column {match.group(1)}>"
    return value


def _snapshot(conn: psycopg.Connection) -> dict[str, list[tuple]]:
    snapshot = {}
    for name, query in _SNAPSHOT_QUERIES.items():
        rows = [tuple(_normal(v) for v in row) for row in conn.execute(query).fetchall()]
        snapshot[name] = sorted(rows, key=repr)
    return snapshot


def _table_oids(conn: psycopg.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT c.relname, c.oid FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relkind = 'r'"
    ).fetchall()
    return dict(rows)


@pytest.mark.db
def test_t2_4_create_schema_matches_spec_and_is_idempotent():
    """T2.4 (SPEC 23.2): create_schema twice on an empty database.

    The expected catalog is that of a second empty database in which the statements of
    SPEC 23.2, read from SPEC, were run.
    """
    with pgutil.temp_database() as reference_dsn:
        pgutil.create_spec_schema(reference_dsn)
        with psycopg.connect(reference_dsn) as ref:
            expected = _snapshot(ref)

        with pgutil.temp_database() as dsn, psycopg.connect(dsn) as conn:
            db.create_schema(conn)
            first = _snapshot(conn)
            assert first == expected

            oids = _table_oids(conn)
            pgutil.add_document(
                conn,
                "TOY_2020_10K",
                corpus="financebench",
                company="Toyco",
                form="Form 10-K",
                source_url="https://example.com/toy.pdf",
                pages=["Page one."],
            )
            db.create_schema(conn)
            assert _snapshot(conn) == first
            assert _table_oids(conn) == oids
            rows = conn.execute("SELECT doc_id FROM documents").fetchall()
            assert rows == [("TOY_2020_10K",)]

            methods = conn.execute(
                "SELECT c.relname, am.amname FROM pg_index i"
                " JOIN pg_class c ON c.oid = i.indexrelid"
                " JOIN pg_am am ON am.oid = c.relam"
                " JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'public'"
            ).fetchall()
            assert methods
            assert not [m for m in methods if m[1] in ("hnsw", "ivfflat")], methods
            for _table, _name, indexdef in first["indexes"]:
                assert "hnsw" not in indexdef.lower() and "ivfflat" not in indexdef.lower()
