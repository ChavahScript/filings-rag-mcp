"""TESTING section 4: storing a corpus, T4.7 to T4.10 (SPEC 3, 4, 21, 23.1, 23.2).

T4.7 and T4.9 build their files in a temporary folder. T4.8 stores toy rows in a
database of its own, and T4.10 reads the development corpus (TESTING, "Databases").
T4.10 compares page texts by their SHA-256, so that no document text is printed.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pgutil
import psycopg
import pytest
from psycopg import sql
from testsupport import spec_block

from filings.chunk import form_label
from filings.ingest import (
    IngestDocument,
    check_files,
    corpus_documents,
    main,
    store_document,
)
from filings.parse import parse_pdf

DIM = 768


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- T4.7 ----------------------------------------------------------------------------

DEV_PDF = "data/dev/pdfs/APPLE_2022_10K.pdf"


def test_t4_7_dev_pins_checked_before_the_database_and_the_model(tmp_path, monkeypatch):
    """T4.7: corpus_documents and check_files on the dev pins; main checks first (SPEC 23.1).

    The folder has no models/, so a main that loaded the model before the check would
    raise another error; psycopg.connect is a fake that records its calls, as in T2.2.
    """
    entry = json.loads(spec_block("21", "json", 0))
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev" / "documents.json").write_text(json.dumps([entry]), encoding="utf-8")
    pdf = tmp_path / DEV_PDF
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"not a pdf")
    sha = _sha256(b"not a pdf")
    pins = tmp_path / "pins" / "dev.sha256"
    pins.parent.mkdir()
    pins.write_text(f"{sha}  {DEV_PDF}\n", encoding="ascii")
    assert not (tmp_path / "models").exists()

    docs = corpus_documents("dev", tmp_path)
    assert docs == [
        IngestDocument(
            "APPLE_2022_10K",
            "dev",
            "Apple",
            "Form 10-K",
            entry["source_url"],
            Path("data/dev/pdfs/APPLE_2022_10K.pdf"),
            sha,
        )
    ]
    assert check_files(docs, tmp_path) is None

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
    monkeypatch.chdir(tmp_path)

    pdf.write_bytes(b"not a pdF")  # one byte changed
    with pytest.raises(ValueError, match=re.escape(DEV_PDF)):
        check_files(docs, tmp_path)
    with pytest.raises(ValueError, match=re.escape(DEV_PDF)):
        main(["--corpus", "dev"])
    assert calls == []

    pdf.unlink()
    with pytest.raises(ValueError, match=re.escape(DEV_PDF)):
        check_files(docs, tmp_path)
    with pytest.raises(ValueError, match=re.escape(DEV_PDF)):
        main(["--corpus", "dev"])
    assert calls == []

    pdf.write_bytes(b"not a pdf")
    pins.write_text("", encoding="ascii")  # the line removed
    with pytest.raises(ValueError, match=re.escape(DEV_PDF)):
        corpus_documents("dev", tmp_path)


# --- T4.8 (db) -----------------------------------------------------------------------


@dataclass
class _Encoding:
    ids: list[int]
    offsets: list[tuple[int, int]]


class WhitespaceTokenizer:
    """The tokenizer of T4.2: one token per run of non-space characters, with its offsets."""

    def encode(self, text: str, add_special_tokens: bool = True) -> _Encoding:
        assert add_special_tokens is False, "SPEC 4: encode(text, add_special_tokens=False)"
        spans = [m.span() for m in re.finditer(r"\S+", text)]
        return _Encoding(ids=list(range(len(spans))), offsets=spans)


def _fake_row(text: str) -> np.ndarray:
    row = np.zeros(DIM, dtype=np.float32)
    row[len(text) % DIM] = 1.0
    return row


class FakeEmbedder:
    """T4.8: the whitespace tokenizer; a text's row is 1 at len(text) % 768, 0 elsewhere."""

    def __init__(self) -> None:
        self.tokenizer = WhitespaceTokenizer()
        self.calls: list[list[str]] = []

    def embed_passages(self, texts) -> np.ndarray:
        texts = list(texts)
        self.calls.append(texts)
        rows = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, text in enumerate(texts):
            rows[i] = _fake_row(text)
        return rows


TABLES = ("documents", "pages", "chunks")


def _rows_as_text(conn: psycopg.Connection, doc_id: str | None = None) -> dict[str, list[str]]:
    """Every row of the three tables, or those of one document, all columns read as text."""
    rows = {}
    for table in TABLES:
        query = sql.SQL("SELECT t::text FROM {} t").format(sql.Identifier(table))
        if doc_id is None:
            found = conn.execute(query).fetchall()
        else:
            found = conn.execute(query + sql.SQL(" WHERE doc_id = %s"), (doc_id,)).fetchall()
        rows[table] = sorted(row[0] for row in found)
    return rows


def _vector(text: str) -> np.ndarray:
    """A pgvector value read as text, "[x,y,...]"."""
    return np.array([float(x) for x in text.strip("[]").split(",")], dtype=np.float32)


@pytest.mark.db
def test_t4_8_store_document_on_a_toy_database():
    """T4.8: rows stored, the same rows when stored again, replaced, E untouched (SPEC 23.1)."""
    d = IngestDocument(
        "D", "dev", "Co", "Form 10-K", "https://example.com/d.pdf", Path("d.pdf"), "ab" * 32
    )
    e = dataclasses.replace(d, doc_id="E")
    embedder = FakeEmbedder()
    page_1 = "Co, Form 10-K, D, page 1\nw0 w1 w2"
    page_3 = "Co, Form 10-K, D, page 3\nw3"

    with (
        pgutil.toy_database() as dsn,
        psycopg.connect(dsn) as conn,
        psycopg.connect(
            dsn, autocommit=True, options="-c default_transaction_read_only=on"
        ) as reader,
    ):
        store_document(conn, e, ["e0"], embedder)
        rows_of_e = _rows_as_text(reader, "E")
        assert [len(rows_of_e[table]) for table in TABLES] == [1, 1, 1]
        embedder.calls.clear()

        assert store_document(conn, d, ["w0 w1 w2", "", "w3"], embedder) == 2
        assert reader.execute(
            "SELECT doc_id, corpus, company, form, source_url, pages, sha256"
            " FROM documents WHERE doc_id = 'D'"
        ).fetchall() == [("D", "dev", "Co", "Form 10-K", "https://example.com/d.pdf", 3, "ab" * 32)]
        assert reader.execute(
            "SELECT page, text FROM pages WHERE doc_id = 'D' ORDER BY page"
        ).fetchall() == [(1, "w0 w1 w2"), (2, ""), (3, "w3")]
        chunks = reader.execute(
            "SELECT key, doc_id, page, idx, corpus, company, start_char, end_char, n_tokens,"
            " embed_text, embedding::text FROM chunks WHERE doc_id = 'D' ORDER BY key"
        ).fetchall()
        assert [row[:10] for row in chunks] == [
            ("D:p1:c0", "D", 1, 0, "dev", "Co", 0, 8, 3, page_1),
            ("D:p3:c0", "D", 3, 0, "dev", "Co", 0, 2, 1, page_3),
        ]
        for row in chunks:
            assert np.array_equal(_vector(row[10]), _fake_row(row[9])), row[0]
        assert embedder.calls == [[page_1, page_3]]
        assert _rows_as_text(reader, "E") == rows_of_e

        before = _rows_as_text(reader)
        assert store_document(conn, d, ["w0 w1 w2", "", "w3"], embedder) == 2
        assert _rows_as_text(reader) == before

        assert store_document(conn, d, ["w9"], embedder) == 1
        assert reader.execute("SELECT pages FROM documents WHERE doc_id = 'D'").fetchall() == [(1,)]
        assert reader.execute("SELECT page, text FROM pages WHERE doc_id = 'D'").fetchall() == [
            (1, "w9")
        ]
        assert reader.execute("SELECT key FROM chunks WHERE doc_id = 'D'").fetchall() == [
            ("D:p1:c0",)
        ]
        assert _rows_as_text(reader, "E") == rows_of_e


# --- T4.9 ----------------------------------------------------------------------------

SUBMISSIONS = "data/edgar/CIK0000066740.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK0000066740.json"
DOC_URL = "https://www.sec.gov/Archives/edgar/data/66740/000006674025000010/mmm-20241231.htm"
DOC_ID = "EDGAR_66740_000006674025000010"

# The handmade submissions JSON of T4.9, then the same with index 1 taken out of the lists.
RECENT = (
    '{"filings": {"recent": {"form": ["10-Q", "10-K"], '
    '"accessionNumber": ["0000066740-25-000020", "0000066740-25-000010"], '
    '"primaryDocument": ["mmm-20250331.htm", "mmm-20241231.htm"]}}}'
)
RECENT_WITHOUT_INDEX_1 = (
    '{"filings": {"recent": {"form": ["10-Q"], '
    '"accessionNumber": ["0000066740-25-000020"], '
    '"primaryDocument": ["mmm-20250331.htm"]}}}'
)


def _fetch(url: str, sha256: str, size: int) -> dict:
    """A fetch of results/edgar-demo.json (SPEC 19); only url and sha256 matter here."""
    return {
        "url": url,
        "fetched_utc": "2026-12-15T10:00:00Z",
        "content_encoding": None,
        "size": size,
        "sha256": sha256,
    }


def _write_edgar_files(folder: Path, submissions: bytes) -> None:
    """The submissions JSON, and results/edgar-demo.json with its fetch and the document's."""
    path = folder / SUBMISSIONS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(submissions)
    results = folder / "results" / "edgar-demo.json"
    results.parent.mkdir(parents=True, exist_ok=True)
    fetches = [
        _fetch(SUBMISSIONS_URL, _sha256(submissions), len(submissions)),
        _fetch(DOC_URL, "cd" * 32, 4096),
    ]
    results.write_text(json.dumps({"meta": {}, "fetches": fetches}), encoding="utf-8")


def test_t4_9_edgar_documents_from_the_fetches(tmp_path):
    """T4.9: doc_id, path, company and form of an EDGAR document fetch (SPEC 19, 23.1)."""
    _write_edgar_files(tmp_path, RECENT.encode())
    assert corpus_documents("edgar", tmp_path) == [
        IngestDocument(
            "EDGAR_66740_000006674025000010",
            "edgar",
            "3M",
            "Form 10-K",
            "https://www.sec.gov/Archives/edgar/data/66740/000006674025000010/mmm-20241231.htm",
            Path("data/edgar/66740/000006674025000010/mmm-20241231.htm"),
            "cd" * 32,
        )
    ]

    # One byte changed, the file still valid JSON; its fetch keeps the old SHA-256.
    original = RECENT.encode()
    changed = RECENT.replace('"10-Q"', '"10-X"').encode()
    assert len(changed) == len(original)
    assert sum(a != b for a, b in zip(changed, original, strict=True)) == 1
    (tmp_path / SUBMISSIONS).write_bytes(changed)
    with pytest.raises(ValueError, match=re.escape(SUBMISSIONS)):
        corpus_documents("edgar", tmp_path)

    # Index 1 taken out of the three lists; the first fetch's SHA-256 is the new file's.
    _write_edgar_files(tmp_path, RECENT_WITHOUT_INDEX_1.encode())
    with pytest.raises(ValueError, match=re.escape(DOC_ID)):
        corpus_documents("edgar", tmp_path)


# --- T4.10 (db, data) ----------------------------------------------------------------


@pytest.mark.db
@pytest.mark.data
def test_t4_10_development_corpus_documents_and_pages(repo_root, dev_pdfs):
    """T4.10: the documents and pages rows of the development corpus (SPEC 3, 21, 23.1)."""
    dsn = pgutil.corpus_dsn()
    pgutil.require_dev_corpus(dsn)
    entries = json.loads((repo_root / "dev" / "documents.json").read_text(encoding="utf-8"))
    assert sorted(entry["doc_id"] for entry in entries) == sorted(pgutil.DEV_DOC_IDS)
    pins = {}
    for line in (repo_root / "pins" / "dev.sha256").read_text(encoding="ascii").splitlines():
        digest, path = line.split("  ", 1)
        pins[path] = digest

    with pgutil.read_only_connector(dsn)() as conn:
        for entry in entries:
            doc_id = entry["doc_id"]
            pdf = dev_pdfs / f"{doc_id}.pdf"
            digest = _sha256(pdf.read_bytes())
            assert digest == pins[f"data/dev/pdfs/{doc_id}.pdf"], doc_id
            pages = parse_pdf(pdf)
            assert conn.execute(
                "SELECT corpus, company, form, source_url, pages, sha256"
                " FROM documents WHERE doc_id = %s",
                (doc_id,),
            ).fetchall() == [
                (
                    "dev",
                    entry["company"],
                    form_label(entry["doc_type"]),
                    entry["source_url"],
                    len(pages),
                    digest,
                )
            ], doc_id
            stored = conn.execute(
                "SELECT page, text FROM pages WHERE doc_id = %s ORDER BY page", (doc_id,)
            ).fetchall()
            assert [(page, _sha256(text.encode())) for page, text in stored] == [
                (page, _sha256(text.encode())) for page, text in enumerate(pages, start=1)
            ], doc_id
