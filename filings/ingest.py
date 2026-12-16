"""Parsing, chunking, embedding and storing the documents of one corpus (SPEC 3 to 5, 23.1)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class IngestDocument:
    doc_id: str
    corpus: str
    company: str
    form: str
    source_url: str
    path: Path
    sha256: str


def corpus_documents(corpus: str, repo: Path) -> list[IngestDocument]:
    raise NotImplementedError


def check_files(docs: list[IngestDocument], repo: Path) -> None:
    raise NotImplementedError


def store_document(conn, doc: IngestDocument, pages: list[str], embedder) -> int:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
