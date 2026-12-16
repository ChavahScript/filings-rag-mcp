"""Full-text, vector and hybrid search (SPEC 6, 7, 23.1)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from pgvector import Vector

from filings.chunk import chunk_key, chunk_order
from filings.chunk import header as chunk_header

# The OR query of SPEC 6: the lexemes of plainto_tsquery joined with | instead of &.
OR_QUERY = "replace(plainto_tsquery('english', %(query)s)::text, ' & ', ' | ')::tsquery"
DEPTH = 50
RRF_K = 60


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
        return chunk_key(self.doc_id, self.page, self.index)

    @property
    def header(self) -> str:
        return chunk_header(self.company, self.form, self.doc_id, self.page)


@dataclass(frozen=True)
class SearchResult:
    vector: list[tuple[str, float]]
    fts: list[tuple[str, float]]
    fused: list[tuple[str, float]]
    passages: list[Passage]


def rrf_fuse(lists: list[list[str]], rrf_k: int = 60, top: int = 10) -> list[tuple[str, float]]:
    """Reciprocal rank fusion (SPEC 7): score(c) = sum of 1 / (rrf_k + rank), ranks from 1.

    Ordered by score descending, then chunk order; the first `top`.
    """
    scores: dict[str, float] = {}
    for keys in lists:
        for rank, key in enumerate(keys, start=1):
            scores[key] = scores.get(key, 0.0) + 1 / (rrf_k + rank)
    ordered = sorted(scores.items(), key=lambda item: (-item[1], chunk_order(item[0])))
    return ordered[:top]


def fts_query_text(conn, query: str) -> str:
    """The tsquery of SPEC 6 for `query`, as PostgreSQL prints it (T6.1)."""
    row = conn.execute(f"SELECT ({OR_QUERY})::text", {"query": query}).fetchone()
    return row[0]


def _scope_condition(scope: Scope) -> tuple[str, dict[str, str]]:
    """The WHERE condition on `chunks` for a scope (SPEC 7), and its parameters."""
    conditions = ["corpus = %(corpus)s"]
    params = {"corpus": scope.corpus}
    if scope.doc_id is not None:
        conditions.append("doc_id = %(doc_id)s")
        params["doc_id"] = scope.doc_id
    if scope.company is not None:
        conditions.append("company = %(company)s")
        params["company"] = scope.company
    return " AND ".join(conditions), params


def vector_search(conn, qvec, scope: Scope, depth: int = 50) -> list[tuple[str, float]]:
    """The chunks of the scope by cosine distance to `qvec`, then chunk order (SPEC 7).

    Exact search: there is no approximate index. The query vector is sent as pgvector's
    text form of its float32 values, which PostgreSQL reads back to the same values.
    """
    condition, params = _scope_condition(scope)
    params["qvec"] = Vector(np.asarray(qvec, dtype=np.float32)).to_text()
    params["depth"] = depth
    rows = conn.execute(
        "SELECT key, embedding <=> %(qvec)s::vector AS distance FROM chunks"
        f" WHERE {condition}"
        ' ORDER BY distance, doc_id COLLATE "C", page, idx LIMIT %(depth)s',
        params,
    ).fetchall()
    return [(key, float(distance)) for key, distance in rows]


def fts_search(conn, query: str, scope: Scope, depth: int = 50) -> list[tuple[str, float]]:
    """The chunks of the scope that match the OR query, by ts_rank(tsv, q, 1) (SPEC 6).

    Ordered by rank descending, then chunk order. A query of stop words only matches
    nothing, so the list is empty.
    """
    condition, params = _scope_condition(scope)
    params["query"] = query
    params["depth"] = depth
    rows = conn.execute(
        f"WITH tsq AS (SELECT {OR_QUERY} AS q)"
        " SELECT key, ts_rank(tsv, tsq.q, 1) AS score FROM chunks, tsq"
        f" WHERE tsv @@ tsq.q AND {condition}"
        ' ORDER BY score DESC, doc_id COLLATE "C", page, idx LIMIT %(depth)s',
        params,
    ).fetchall()
    return [(key, float(score)) for key, score in rows]


def _passages(conn, keys: list[str]) -> list[Passage]:
    """The passage of each key, in the order of `keys`.

    A chunk's stored `embed_text` is its header, "\\n", then its chunk text (SPEC 4); the
    passage's text is what follows the header.
    """
    rows = conn.execute(
        "SELECT c.key, c.doc_id, c.page, c.idx, c.company, d.form, c.embed_text"
        " FROM chunks c JOIN documents d ON d.doc_id = c.doc_id WHERE c.key = ANY(%s)",
        (keys,),
    ).fetchall()
    by_key = {}
    for key, doc_id, page, index, company, form, stored in rows:
        prefix = chunk_header(company, form, doc_id, page) + "\n"
        if not stored.startswith(prefix):
            raise ValueError(f"chunk {key}: its embed_text does not start with its header")
        by_key[key] = Passage(doc_id, page, index, company, form, stored[len(prefix) :])
    return [by_key[key] for key in keys]


def hybrid_search(conn, embedder, query: str, scope: Scope, k: int = 10) -> SearchResult:
    """The hybrid search of SPEC 7: the vector and full-text lists at depth 50, fused by RRF.

    `passages[i]` is P(i + 1), the passage of the i-th key of `fused`.
    """
    qvec = embedder.embed_query(query)
    vector = vector_search(conn, qvec, scope, depth=DEPTH)
    fts = fts_search(conn, query, scope, depth=DEPTH)
    fused = rrf_fuse([[key for key, _ in vector], [key for key, _ in fts]], RRF_K, top=k)
    passages = _passages(conn, [key for key, _ in fused])
    return SearchResult(vector=vector, fts=fts, fused=fused, passages=passages)
