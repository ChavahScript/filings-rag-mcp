"""TESTING section 4: chunks (SPEC 4, 23.1).

T4.2 and T4.6 use a fake tokenizer (SPEC 23.1): any object whose
encode(text, add_special_tokens=False) returns an object with .ids and .offsets.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pytest
from testsupport import expect_error

from filings.chunk import (
    chunk_key,
    chunk_order,
    chunk_page,
    embed_text,
    form_label,
    header,
    parse_chunk_key,
    window_bounds,
)


@dataclass
class _Encoding:
    ids: list[int]
    offsets: list[tuple[int, int]]


class WhitespaceTokenizer:
    """One token per run of non-space characters, with its character offsets."""

    def encode(self, text: str, add_special_tokens: bool = True) -> _Encoding:
        assert add_special_tokens is False, "SPEC 4: encode(text, add_special_tokens=False)"
        spans = [m.span() for m in re.finditer(r"\S+", text)]
        return _Encoding(ids=list(range(len(spans))), offsets=spans)


# --- T4.1 ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("n", "windows"),
    [
        (0, []),
        (1, [(0, 1)]),
        (383, [(0, 383)]),
        (384, [(0, 384)]),
        (385, [(0, 384), (320, 385)]),
        (704, [(0, 384), (320, 704)]),
        (705, [(0, 384), (320, 704), (640, 705)]),
        (1000, [(0, 384), (320, 704), (640, 1000)]),
        (1024, [(0, 384), (320, 704), (640, 1024)]),
        (1025, [(0, 384), (320, 704), (640, 1024), (960, 1025)]),
    ],
)
def test_t4_1_window_bounds(n, windows):
    """T4.1: window_bounds(n) with size 384 and stride 320 (SPEC 4)."""
    assert window_bounds(n) == windows
    assert window_bounds(n, size=384, stride=320) == windows


# --- T4.2 ----------------------------------------------------------------------------


def test_t4_2_chunk_page_with_a_whitespace_tokenizer():
    """T4.2: chunk text, offsets and keys (SPEC 4)."""
    tok = WhitespaceTokenizer()
    chunks = chunk_page("D", 1, "w0 w1 w2 w3 w4", tok, size=3, stride=2)
    assert [c.text for c in chunks] == ["w0 w1 w2", "w2 w3 w4"]
    assert [c.start for c in chunks] == [0, 6]
    assert [c.end for c in chunks] == [8, 14]
    assert [c.key for c in chunks] == ["D:p1:c0", "D:p1:c1"]
    assert chunk_page("D", 1, "", tok, size=3, stride=2) == []


# --- T4.3 ----------------------------------------------------------------------------


def test_t4_3_keys_and_chunk_order():
    """T4.3: chunk keys and chunk order (SPEC 4)."""
    assert chunk_key("3M_2018_10K", 59, 0) == "3M_2018_10K:p59:c0"
    assert parse_chunk_key("EDGAR_66740_0000066740-25-000010:p3:c1") == (
        "EDGAR_66740_0000066740-25-000010",
        3,
        1,
    )
    keys = ["A:p10:c0", "A:p9:c1", "Pfizer_x:p1:c0", "PFIZER_x:p1:c0", "A:p9:c0"]
    assert sorted(keys, key=chunk_order) == [
        "A:p9:c0",
        "A:p9:c1",
        "A:p10:c0",
        "PFIZER_x:p1:c0",
        "Pfizer_x:p1:c0",
    ]


# --- T4.4 ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("doc_type", "form"),
    [
        ("10k", "Form 10-K"),
        ("10q", "Form 10-Q"),
        ("8k", "Form 8-K"),
        ("Earnings", "Earnings release"),
    ],
)
def test_t4_4_form_labels(doc_type, form):
    """T4.4: form labels (SPEC 4)."""
    assert form_label(doc_type) == form


@pytest.mark.parametrize("doc_type", ["10K", "earnings", "10-K", "Form 10-K", "20f", ""])
def test_t4_4_any_other_doc_type_raises(doc_type):
    """T4.4: anything else raises (SPEC 4)."""
    expect_error(form_label, doc_type)


def test_t4_4_header():
    """T4.4: the header (SPEC 4)."""
    assert header("3M", "Form 10-K", "3M_2018_10K", 59) == "3M, Form 10-K, 3M_2018_10K, page 59"


# --- T4.5 (model, data) --------------------------------------------------------------

# SPEC 21: the development documents, with the company and doc_type of each.
DEV_DOCUMENTS = {
    "APPLE_2022_10K": ("Apple", "10k"),
    "MCDONALDS_2022_10K": ("McDonald's", "10k"),
    "ORACLE_2023_10K": ("Oracle", "10k"),
    "SALESFORCE_2023_10K": ("Salesforce", "10k"),
    "EBAY_2023Q2_10Q": ("eBay", "10q"),
    "INTEL_2023Q1_EARNINGS": ("Intel", "Earnings"),
}


def _within(span: tuple[int, int], start: int, end: int) -> bool:
    return start <= span[0] and span[1] <= end


@pytest.mark.model
@pytest.mark.data
def test_t4_5_every_chunk_of_the_development_documents(model_dir, dev_pdfs):
    """T4.5: windows, overlap, cover, text and embed_text size (SPEC 4, 21).

    The pages' tokens are counted again with tokenizer.json loaded on its own, with
    truncation and padding off (SPEC 4).
    """
    from tokenizers import Tokenizer

    from filings.embed import load_tokenizer
    from filings.parse import parse_pdf

    check = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    check.no_truncation()
    check.no_padding()
    tokenizer = load_tokenizer(model_dir)

    n_chunks = 0
    for doc_id, (company, doc_type) in DEV_DOCUMENTS.items():
        pages = parse_pdf(dev_pdfs / f"{doc_id}.pdf")
        form = form_label(doc_type)
        for page_no, text in enumerate(pages, start=1):
            where = f"{doc_id} page {page_no}"
            spans = check.encode(text, add_special_tokens=False).offsets
            chunks = chunk_page(doc_id, page_no, text, tokenizer)
            if not spans:
                assert chunks == [], where
                continue
            assert chunks, where
            for chunk in chunks:
                assert chunk.n_tokens <= 384, where
                assert chunk.text == text[chunk.start : chunk.end], where
                indexed = embed_text(header(company, form, doc_id, page_no), chunk.text, tokenizer)
                assert len(check.encode(indexed, add_special_tokens=False).ids) <= 510, where
            for before, after in zip(chunks, chunks[1:], strict=False):
                shared = [
                    s
                    for s in spans
                    if _within(s, before.start, before.end) and _within(s, after.start, after.end)
                ]
                assert len(shared) == 64, where
            uncovered = [s for s in spans if not any(_within(s, c.start, c.end) for c in chunks)]
            assert uncovered == [], where
            n_chunks += len(chunks)
    assert n_chunks > 0


# --- T4.6 ----------------------------------------------------------------------------


def test_t4_6_embed_text_over_510_tokens_raises():
    """T4.6: an embed_text over 510 tokens raises; nothing is truncated (SPEC 4, 23.1)."""
    tok = WhitespaceTokenizer()
    head = "Acme, Form 10-K, ACME_2022_10K, page 1"  # 6 tokens for this tokenizer
    fits = " ".join(f"w{i}" for i in range(504))  # 6 + 504 = 510 tokens
    assert embed_text(head, fits, tok) == head + "\n" + fits
    over = " ".join(f"w{i}" for i in range(505))  # 511 tokens
    with pytest.raises(ValueError):
        embed_text(head, over, tok)
