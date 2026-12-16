"""TESTING sections 6 and 7: full-text and hybrid search (SPEC 4, 6, 7, 23.1)."""

from __future__ import annotations

import json

import numpy as np
import pgutil
import psycopg
import pytest
from testsupport import shared_embedder

from filings.search import Scope, fts_query_text, fts_search, hybrid_search, rrf_fuse, vector_search

# --- Section 6: full-text search ---------------------------------------------------------


def _toy_fts_rows(conn: psycopg.Connection) -> dict[str, str]:
    """T6.3's toy chunks A, B and C, one per page of one document, in corpus financebench."""
    texts = {
        "A": "Revenue was flat.",
        "B": "Revenue growth was strong.",
        "C": "The weather was mild.",
    }
    pgutil.add_document(
        conn,
        "TOY_2020_10K",
        corpus="financebench",
        company="Toyco",
        form="Form 10-K",
        source_url="https://example.com/toy.pdf",
        pages=list(texts.values()),
    )
    keys = {}
    for page, (name, text) in enumerate(texts.items(), start=1):
        keys[name] = pgutil.add_chunk(
            conn,
            "TOY_2020_10K",
            page,
            0,
            corpus="financebench",
            company="Toyco",
            embed_text=text,
            embedding=pgutil.unit_vector(page),
        )
    return keys


@pytest.mark.db
def test_t6_1_query_text():
    """T6.1 (SPEC 6): the OR query of a question, as PostgreSQL prints it.

    CHECK on PostgreSQL 17.12 (TESTING): if it differs, find out which side is wrong
    before changing anything.
    """
    with pgutil.temp_database() as dsn, psycopg.connect(dsn) as conn:
        text = fts_query_text(conn, "What was the revenue growth in 2022?")
    assert text == "'revenu' | 'growth' | '2022'"


@pytest.mark.db
def test_t6_2_stop_words_only_give_an_empty_list():
    """T6.2 (SPEC 6): a query of stop words only gives an empty full-text list, no error."""
    with pgutil.toy_database() as dsn, psycopg.connect(dsn) as conn:
        _toy_fts_rows(conn)
        result = fts_search(conn, "what is the", Scope("financebench"))
    assert result == []


@pytest.mark.db
def test_t6_3_rank_order():
    """T6.3 (SPEC 6): order [B, A]; C absent."""
    with pgutil.toy_database() as dsn, psycopg.connect(dsn) as conn:
        keys = _toy_fts_rows(conn)
        result = fts_search(conn, "revenue growth", Scope("financebench"))
    assert [key for key, _score in result] == [keys["B"], keys["A"]]


@pytest.mark.db
def test_t6_4_ties_in_chunk_order_collate_c():
    """T6.4 (SPEC 4, 6): equal texts in PFIZER_x and Pfizer_x: PFIZER_x first (COLLATE "C")."""
    with pgutil.toy_database() as dsn, psycopg.connect(dsn) as conn:
        keys = []
        for doc_id in ("Pfizer_x", "PFIZER_x"):
            pgutil.add_document(
                conn,
                doc_id,
                corpus="financebench",
                company="Pfizer",
                form="Form 10-K",
                source_url="https://example.com/x.pdf",
                pages=["Revenue growth was strong."],
            )
            keys.append(
                pgutil.add_chunk(
                    conn,
                    doc_id,
                    1,
                    0,
                    corpus="financebench",
                    company="Pfizer",
                    embed_text="Revenue growth was strong.",
                    embedding=pgutil.unit_vector(0),
                )
            )
        result = fts_search(conn, "revenue growth", Scope("financebench"))
    assert [key for key, _score in result] == ["PFIZER_x:p1:c0", "Pfizer_x:p1:c0"]


# --- Section 7: hybrid search ------------------------------------------------------------

A, B, C, D = "d:p1:c0", "d:p2:c0", "d:p3:c0", "d:p4:c0"
TOL = 1e-15


def _assert_fused(result, expected):
    assert [key for key, _ in result] == [key for key, _ in expected]
    for (_, score), (_, want) in zip(result, expected, strict=True):
        assert abs(score - want) <= TOL, (score, want)


def test_t7_1_rrf_two_lists():
    """T7.1 (SPEC 7): RRF with k = 60, tolerance 1e-15."""
    expected = [
        (A, 0.03252247488101534),  # 123/3782
        (C, 0.032266458495966696),  # 124/3843
        (B, 0.016129032258064516),  # 1/62
        (D, 0.015873015873015872),  # 1/63
    ]
    _assert_fused(rrf_fuse([[A, B, C], [C, A, D]]), expected)


def test_t7_2_rrf_tie_in_chunk_order():
    """T7.2 (SPEC 7): both 1/61; order [A, B]."""
    _assert_fused(rrf_fuse([[B], [A]]), [(A, 1 / 61), (B, 1 / 61)])


def test_t7_3_rank_50_of_one_list():
    """T7.3 (SPEC 7): a key at rank 50 of one list only scores 1/110."""
    keys = [f"d:p{page}:c0" for page in range(1, 51)]
    result = dict(rrf_fuse([keys, []], top=50))
    assert abs(result[keys[49]] - 0.00909090909090909) <= TOL


def test_t7_4_top():
    """T7.4 (SPEC 7): top=10 with 15 distinct keys gives 10; with 3 keys, 3."""
    keys = [f"d:p{page}:c0" for page in range(1, 16)]
    fifteen = rrf_fuse([keys[:9], keys[6:]], top=10)
    assert len(fifteen) == 10
    assert len({key for key, _ in fifteen}) == 10
    three = rrf_fuse([[A, B], [B, C]], top=10)
    assert len(three) == 3
    assert {key for key, _ in three} == {A, B, C}


@pytest.mark.db
def test_t7_5_scopes():
    """T7.5 (SPEC 7): single returns only its document; shared only corpus financebench.

    A development chunk and an EDGAR chunk have the text and the vector of a FinanceBench
    chunk; a second FinanceBench document has them too, so that `single` must narrow.
    """
    text = "Revenue growth was strong."
    docs = [
        ("FBA_2020_10K", "financebench"),
        ("FBB_2021_10K", "financebench"),
        ("DEVA_2022_10K", "dev"),
        ("EDGARA_2023_10K", "edgar"),
    ]
    qvec = np.array(pgutil.unit_vector(0), dtype=np.float32)
    with pgutil.toy_database() as dsn, psycopg.connect(dsn) as conn:
        for doc_id, corpus in docs:
            pgutil.add_document(
                conn,
                doc_id,
                corpus=corpus,
                company="Toyco",
                form="Form 10-K",
                source_url="https://example.com/x.pdf",
                pages=[text],
            )
            pgutil.add_chunk(
                conn,
                doc_id,
                1,
                0,
                corpus=corpus,
                company="Toyco",
                embed_text=text,
                embedding=pgutil.unit_vector(0),
            )
        single = Scope("financebench", doc_id="FBA_2020_10K")
        shared = Scope("financebench")
        lists = {
            "single vector": vector_search(conn, qvec, single),
            "single fts": fts_search(conn, "revenue growth", single),
            "shared vector": vector_search(conn, qvec, shared),
            "shared fts": fts_search(conn, "revenue growth", shared),
        }
    for name in ("single vector", "single fts"):
        assert [key for key, _ in lists[name]] == ["FBA_2020_10K:p1:c0"], name
    for name in ("shared vector", "shared fts"):
        keys = [key for key, _ in lists[name]]
        assert sorted(keys) == ["FBA_2020_10K:p1:c0", "FBB_2021_10K:p1:c0"], name


def _chunk_order(key: str) -> tuple[str, int, int]:
    """Chunk order of SPEC 4: doc_id in code-point order, then page and index as numbers."""
    doc_id, page, index = key.rsplit(":", 2)
    return (doc_id, int(page[1:]), int(index[1:]))


@pytest.mark.db
@pytest.mark.model
def test_t7_6_vector_list_matches_brute_force(model_dir):
    """T7.6 (SPEC 7): the vector list against a float64 brute-force cosine search.

    The five queries of TESTING section 7, each over Scope("dev"). At every rank i <= 50
    the float64 distance of the database's key and the reference distance at rank i differ
    by at most 1e-6, and two keys swap places only if their reference distances differ by
    at most 1e-6.
    """
    dsn = pgutil.corpus_dsn()
    pgutil.require_dev_corpus(dsn)
    embedder = shared_embedder(model_dir)
    scope = Scope("dev")
    with pgutil.read_only_connector(dsn)() as conn:
        rows = conn.execute(
            "SELECT key, embedding::text FROM chunks WHERE corpus = 'dev'"
        ).fetchall()
        keys = [key for key, _ in rows]
        matrix = np.array([json.loads(text) for _, text in rows], dtype=np.float64)
        norms = np.linalg.norm(matrix, axis=1)
        for query in pgutil.DEV_QUERIES:
            qvec = embedder.embed_query(query)
            q = np.asarray(qvec, dtype=np.float64)
            distances = 1.0 - (matrix @ q) / (norms * np.linalg.norm(q))
            distance = dict(zip(keys, distances.tolist(), strict=True))
            reference = sorted(keys, key=lambda k: (distance[k], _chunk_order(k)))
            reference_rank = {k: i for i, k in enumerate(reference)}

            got = [key for key, _ in vector_search(conn, qvec, scope, depth=50)]
            assert len(got) == min(50, len(keys)), query
            assert len(set(got)) == len(got), query
            for i, key in enumerate(got):
                assert abs(distance[key] - distance[reference[i]]) <= 1e-6, (query, i, key)
            for i in range(len(got)):
                for j in range(i + 1, len(got)):
                    if reference_rank[got[i]] > reference_rank[got[j]]:
                        gap = abs(distance[got[i]] - distance[got[j]])
                        assert gap <= 1e-6, (query, got[i], got[j])


@pytest.mark.db
def test_t7_7_equal_vectors_in_chunk_order():
    """T7.7 (SPEC 4, 7): two equal vectors in PFIZER_x and Pfizer_x: PFIZER_x first."""
    qvec = np.array(pgutil.unit_vector(0), dtype=np.float32)
    with pgutil.toy_database() as dsn, psycopg.connect(dsn) as conn:
        for doc_id in ("Pfizer_x", "PFIZER_x"):
            pgutil.add_document(
                conn,
                doc_id,
                corpus="financebench",
                company="Pfizer",
                form="Form 10-K",
                source_url="https://example.com/x.pdf",
                pages=["Revenue growth was strong."],
            )
            pgutil.add_chunk(
                conn,
                doc_id,
                1,
                0,
                corpus="financebench",
                company="Pfizer",
                embed_text="Revenue growth was strong.",
                embedding=pgutil.unit_vector(0),
            )
        result = vector_search(conn, qvec, Scope("financebench"))
    assert [key for key, _ in result] == ["PFIZER_x:p1:c0", "Pfizer_x:p1:c0"]


@pytest.mark.db
@pytest.mark.model
@pytest.mark.data
def test_t7_8_hybrid_search_on_each_development_document(model_dir, dev_pdfs):
    """T7.8 (SPEC 7, 23.1): hybrid_search over each development document, five queries.

    At most 10 passages, all from D; `fused` has as many entries, and the passages' keys
    are its keys in order, so that passages[i] is P(i + 1); for each passage,
    header + "\\n" + text equals its chunk's stored embed_text.
    """
    dsn = pgutil.corpus_dsn()
    pgutil.require_dev_corpus(dsn)
    embedder = shared_embedder(model_dir)
    with pgutil.read_only_connector(dsn)() as conn:
        for doc_id in pgutil.DEV_DOC_IDS:
            for query in pgutil.DEV_QUERIES:
                result = hybrid_search(conn, embedder, query, Scope("dev", doc_id=doc_id))
                passages = result.passages
                assert len(passages) <= 10, (doc_id, query)
                assert all(p.doc_id == doc_id for p in passages), (doc_id, query)
                fused = [key for key, _ in result.fused]
                assert len(fused) == len(passages), (doc_id, query)
                assert [p.key for p in passages] == fused, (doc_id, query)
                for passage in passages:
                    stored = conn.execute(
                        "SELECT embed_text FROM chunks WHERE key = %s", (passage.key,)
                    ).fetchall()
                    assert stored == [(passage.header + "\n" + passage.text,)], passage.key
