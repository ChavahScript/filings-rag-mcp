"""Parsing, chunking, embedding and storing the documents of one corpus (SPEC 3 to 5, 23.1)."""

from __future__ import annotations

import argparse
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from pgvector.psycopg import register_vector

from filings.chunk import chunk_page, embed_text, form_label, header
from filings.db import connect, create_schema
from filings.edgar import split_html_pages
from filings.embed import Embedder
from filings.files import read_json, sha256_bytes
from filings.parse import parse_pdf
from filings.questions import load_documents

logger = logging.getLogger(__name__)

CORPORA = ("financebench", "dev", "edgar")
MODEL_DIR = Path("models/bge-base-en-v1.5")

FINANCEBENCH_FILE = Path("data/financebench/financebench_merged.jsonl")
FINANCEBENCH_PINS = Path("pins/financebench.sha256")
FINANCEBENCH_PDFS = Path("data/financebench/pdfs")

DEV_DOCUMENTS = Path("dev/documents.json")
DEV_KEYS = {"doc_id", "company", "doc_type", "source_url"}
DEV_PINS = Path("pins/dev.sha256")
DEV_PDFS = Path("data/dev/pdfs")

EDGAR_RESULTS = Path("results/edgar-demo.json")
EDGAR_DIR = Path("data/edgar")
EDGAR_DOCUMENT_PREFIX = "https://www.sec.gov/Archives/edgar/data/"
EDGAR_SUBMISSIONS_PREFIX = "https://data.sec.gov/submissions/"
EDGAR_COMPANIES = {66740: "3M", 77476: "PepsiCo", 732712: "Verizon"}  # SPEC 19

# A line that `shasum -a 256` prints: 64 lowercase hex digits, two spaces, the path.
PIN_LINE = re.compile(r"([0-9a-f]{64})  (.+)")


@dataclass(frozen=True)
class IngestDocument:
    doc_id: str
    corpus: str
    company: str
    form: str
    source_url: str
    path: Path
    sha256: str


def _read_pins(repo: Path, pins: Path) -> dict[str, str]:
    """The lines of a pins file, in file order: each path from the repository root -> SHA-256."""
    digests: dict[str, str] = {}
    lines = (repo / pins).read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines, start=1):
        match = PIN_LINE.fullmatch(line)
        if match is None:
            raise ValueError(f"{pins.as_posix()}: line {number} is not `<sha256>  <path>`")
        digest, path = match.groups()
        if digests.setdefault(path, digest) != digest:
            raise ValueError(f"{pins.as_posix()}: two lines for {path} give different SHA-256")
    return digests


def _pin(digests: dict[str, str], path: Path, pins: Path) -> str:
    digest = digests.get(path.as_posix())
    if digest is None:
        raise ValueError(f"{path.as_posix()}: no line in {pins.as_posix()}")
    return digest


def _read_checked(repo: Path, path: Path, expected: str, against: str) -> bytes:
    """The bytes of `repo / path`; ValueError naming the file if it is missing or differs."""
    try:
        data = (repo / path).read_bytes()
    except FileNotFoundError as exc:
        raise ValueError(f"{path.as_posix()}: the file is missing") from exc
    actual = sha256_bytes(data)
    if actual != expected:
        raise ValueError(f"{path.as_posix()}: its SHA-256 {actual} is not {expected}, {against}")
    return data


def _financebench_documents(repo: Path) -> list[IngestDocument]:
    """The FinanceBench file is checked against the first line of its pins before it is read."""
    digests = _read_pins(repo, FINANCEBENCH_PINS)
    first = next(iter(digests.items()), None)
    if first is None or first[0] != FINANCEBENCH_FILE.as_posix():
        raise ValueError(
            f"{FINANCEBENCH_PINS.as_posix()}: its first line does not pin"
            f" {FINANCEBENCH_FILE.as_posix()}"
        )
    against = f"its line in {FINANCEBENCH_PINS.as_posix()}"
    _read_checked(repo, FINANCEBENCH_FILE, first[1], against)
    docs = []
    for info in load_documents(repo / FINANCEBENCH_FILE):
        path = FINANCEBENCH_PDFS / f"{info.doc_name}.pdf"
        form = form_label(info.doc_type)
        sha = _pin(digests, path, FINANCEBENCH_PINS)
        docs.append(
            IngestDocument(
                info.doc_name, "financebench", info.company, form, info.doc_link, path, sha
            )
        )
    return docs


def _dev_documents(repo: Path) -> list[IngestDocument]:
    digests = _read_pins(repo, DEV_PINS)
    entries = read_json(repo / DEV_DOCUMENTS)
    if not isinstance(entries, list):
        raise ValueError(f"{DEV_DOCUMENTS.as_posix()}: not a JSON array")
    docs = []
    for number, entry in enumerate(entries, start=1):
        if (
            not isinstance(entry, dict)
            or set(entry) != DEV_KEYS
            or not all(isinstance(entry[key], str) for key in DEV_KEYS)
        ):
            raise ValueError(
                f"{DEV_DOCUMENTS.as_posix()}: entry {number} does not have exactly the string"
                " keys doc_id, company, doc_type and source_url (SPEC 21)"
            )
        doc_id = entry["doc_id"]
        path = DEV_PDFS / f"{doc_id}.pdf"
        form = form_label(entry["doc_type"])
        sha = _pin(digests, path, DEV_PINS)
        docs.append(
            IngestDocument(doc_id, "dev", entry["company"], form, entry["source_url"], path, sha)
        )
    return docs


def _edgar_form(repo: Path, fetches: dict[str, dict], cik: int, accession: str, doc_id: str) -> str:
    """The form as filed: `filings.recent.form` at the accession, in the submissions JSON.

    The JSON is first checked against the SHA-256 of its own fetch (SPEC 19, 23.1).
    """
    name = f"CIK{cik:010d}.json"
    path = EDGAR_DIR / name
    fetch = fetches.get(EDGAR_SUBMISSIONS_PREFIX + name)
    if fetch is None:
        raise ValueError(f"{path.as_posix()}: {EDGAR_RESULTS.as_posix()} has no fetch of it")
    against = f"the SHA-256 of its fetch in {EDGAR_RESULTS.as_posix()}"
    recent = json.loads(_read_checked(repo, path, fetch["sha256"], against))["filings"]["recent"]
    for form, number in zip(recent["form"], recent["accessionNumber"], strict=True):
        if number.replace("-", "") == accession:
            return form
    raise ValueError(f"{doc_id}: {path.as_posix()} has no accession {accession}")


def _edgar_documents(repo: Path) -> list[IngestDocument]:
    """The document fetches of results/edgar-demo.json (SPEC 19, 23.1)."""
    fetches = read_json(repo / EDGAR_RESULTS)["fetches"]
    by_url = {fetch["url"]: fetch for fetch in fetches}
    docs = []
    for fetch in fetches:
        url = fetch["url"]
        if not url.startswith(EDGAR_DOCUMENT_PREFIX):
            continue
        parts = url[len(EDGAR_DOCUMENT_PREFIX) :].split("/")
        if (
            len(parts) != 3
            or not re.fullmatch(r"[1-9][0-9]*", parts[0])
            or not re.fullmatch(r"[0-9]+", parts[1])
            or parts[2] in ("", ".", "..")
        ):
            raise ValueError(
                f"{EDGAR_RESULTS.as_posix()}: {url} is not"
                f" {EDGAR_DOCUMENT_PREFIX}<cik>/<accession>/<name>"
            )
        cik_text, accession, name = parts
        doc_id = f"EDGAR_{cik_text}_{accession}"
        company = EDGAR_COMPANIES.get(int(cik_text))
        if company is None:
            raise ValueError(f"{doc_id}: CIK {cik_text} is not 66740, 77476 or 732712 (SPEC 19)")
        form = "Form " + _edgar_form(repo, by_url, int(cik_text), accession, doc_id)
        path = EDGAR_DIR / cik_text / accession / name
        docs.append(IngestDocument(doc_id, "edgar", company, form, url, path, fetch["sha256"]))
    return docs


def corpus_documents(corpus: str, repo: Path) -> list[IngestDocument]:
    """The documents of a corpus, sorted by doc_id in code-point order; no document is read."""
    if corpus == "financebench":
        docs = _financebench_documents(repo)
    elif corpus == "dev":
        docs = _dev_documents(repo)
    elif corpus == "edgar":
        docs = _edgar_documents(repo)
    else:
        raise ValueError(f"corpus: {corpus!r} is not financebench, dev or edgar")
    return sorted(docs, key=lambda doc: doc.doc_id)


def check_files(docs: list[IngestDocument], repo: Path) -> None:
    """ValueError naming the first file, in the order of `docs`, missing or unlike its pin."""
    for doc in docs:
        _read_checked(repo, doc.path, doc.sha256, "its pin")


def store_document(conn, doc: IngestDocument, pages: list[str], embedder) -> int:
    """Stores one document whose clean page texts are `pages`; returns its number of chunks.

    The vectors come from one call of `embed_passages`, in chunk order, and from none when
    there is no chunk. The document's old rows are replaced in one transaction, committed
    before this returns, and no other document's rows change (SPEC 23.1).
    """
    chunks = []
    texts = []
    for page, text in enumerate(pages, start=1):
        page_header = header(doc.company, doc.form, doc.doc_id, page)
        for chunk in chunk_page(doc.doc_id, page, text, embedder.tokenizer):
            chunks.append(chunk)
            texts.append(embed_text(page_header, chunk.text, embedder.tokenizer))
    vectors = embedder.embed_passages(texts) if texts else []
    chunk_rows = [
        (
            chunk.key,
            doc.doc_id,
            chunk.page,
            chunk.index,
            doc.corpus,
            doc.company,
            chunk.start,
            chunk.end,
            chunk.n_tokens,
            text,
            vector,
        )
        for chunk, text, vector in zip(chunks, texts, vectors, strict=True)
    ]

    register_vector(conn)
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM chunks WHERE doc_id = %s", (doc.doc_id,))
        cur.execute("DELETE FROM pages WHERE doc_id = %s", (doc.doc_id,))
        cur.execute("DELETE FROM documents WHERE doc_id = %s", (doc.doc_id,))
        cur.execute(
            "INSERT INTO documents (doc_id, corpus, company, form, source_url, pages, sha256)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (doc.doc_id, doc.corpus, doc.company, doc.form, doc.source_url, len(pages), doc.sha256),
        )
        cur.executemany(
            "INSERT INTO pages (doc_id, page, text) VALUES (%s, %s, %s)",
            [(doc.doc_id, page, text) for page, text in enumerate(pages, start=1)],
        )
        if chunk_rows:
            cur.executemany(
                "INSERT INTO chunks (key, doc_id, page, idx, corpus, company, start_char,"
                " end_char, n_tokens, embed_text, embedding)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                chunk_rows,
            )
    # Inside a transaction that the caller had opened, the block above is a savepoint:
    # commit here, so that the rows are committed when this returns.
    conn.commit()
    return len(chunks)


def _document_pages(repo: Path, doc: IngestDocument) -> list[str]:
    """The clean page texts: parse_pdf for a PDF; for EDGAR, the HTML split at page breaks."""
    if doc.corpus != "edgar":
        return parse_pdf(repo / doc.path)
    try:
        html = (repo / doc.path).read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{doc.path.as_posix()}: not UTF-8 ({exc})") from exc
    return split_html_pages(html)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.ingest",
        description="Parse, chunk, embed and store the documents of one corpus (SPEC 23.1).",
    )
    parser.add_argument("--corpus", required=True, choices=CORPORA)
    args = parser.parse_args(argv)

    repo = Path.cwd()
    docs = corpus_documents(args.corpus, repo)
    check_files(docs, repo)
    with connect() as conn:
        create_schema(conn)
        embedder = Embedder(MODEL_DIR)
        for doc in docs:
            pages = _document_pages(repo, doc)
            n_chunks = store_document(conn, doc, pages, embedder)
            logger.info("%s: %d pages, %d chunks", doc.doc_id, len(pages), n_chunks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
