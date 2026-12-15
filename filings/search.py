"""Full-text, vector and hybrid search (SPEC 6, 7, 23.1)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scope:
    corpus: str
    doc_id: str | None = None
    company: str | None = None


@dataclass(frozen=True)
class Passage:
    doc_id: str
    page: int
    index: int
    company: str
    form: str
    text: str

    @property
    def key(self) -> str:
        raise NotImplementedError

    @property
    def header(self) -> str:
        raise NotImplementedError


@dataclass(frozen=True)
class SearchResult:
    vector: list[tuple[str, float]]
    fts: list[tuple[str, float]]
    fused: list[tuple[str, float]]
    passages: list[Passage]


def rrf_fuse(lists: list[list[str]], rrf_k: int = 60, top: int = 10) -> list[tuple[str, float]]:
    raise NotImplementedError


def fts_query_text(conn, query: str) -> str:
    raise NotImplementedError


def vector_search(conn, qvec, scope: Scope, depth: int = 50) -> list[tuple[str, float]]:
    raise NotImplementedError


def fts_search(conn, query: str, scope: Scope, depth: int = 50) -> list[tuple[str, float]]:
    raise NotImplementedError


def hybrid_search(conn, embedder, query: str, scope: Scope, k: int = 10) -> SearchResult:
    raise NotImplementedError
