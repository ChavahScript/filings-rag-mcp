"""Chunks (SPEC 4, 23.1).

A tokenizer is any object whose `encode(text, add_special_tokens=False)` returns an object
with `.ids` and `.offsets`, the character offsets of each token in `text` (SPEC 23.1).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# SPEC 4: the form of each FinanceBench doc_type, case and spelling included.
FORM_LABELS = {
    "10k": "Form 10-K",
    "10q": "Form 10-Q",
    "8k": "Form 8-K",
    "Earnings": "Earnings release",
}
_KEY = re.compile(r"(.+):p([0-9]+):c([0-9]+)")


def window_bounds(n_tokens: int, size: int = 384, stride: int = 320) -> list[tuple[int, int]]:
    """The token windows [start, end) of a page of `n_tokens` tokens (SPEC 4).

    None for 0 tokens; one window for at most `size`; otherwise [s, min(s + size, T)) for
    s = 0, stride, 2 * stride, ..., ending with the first window that reaches T.
    """
    if n_tokens < 0:
        raise ValueError(f"a page cannot have {n_tokens} tokens")
    if size < 1 or not 0 < stride <= size:
        raise ValueError(f"windows of size {size} and stride {stride} do not cover a page")
    if n_tokens == 0:
        return []
    bounds = []
    start = 0
    while True:
        end = min(start + size, n_tokens)
        bounds.append((start, end))
        if end == n_tokens:
            return bounds
        start += stride


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    page: int
    index: int
    text: str
    start: int
    end: int
    n_tokens: int

    @property
    def key(self) -> str:
        return chunk_key(self.doc_id, self.page, self.index)


def chunk_page(
    doc_id: str, page: int, text: str, tokenizer, size: int = 384, stride: int = 320
) -> list[Chunk]:
    """The chunks of one page's clean text, numbered 0, 1, ... (SPEC 4).

    A chunk's text is the slice of `text` from the start offset of its window's first token
    to the end offset of its last token; `n_tokens` is the number of tokens in its window.
    """
    encoding = tokenizer.encode(text, add_special_tokens=False)
    offsets = encoding.offsets
    chunks = []
    for index, (first, stop) in enumerate(window_bounds(len(encoding.ids), size, stride)):
        start = offsets[first][0]
        end = offsets[stop - 1][1]
        chunks.append(Chunk(doc_id, page, index, text[start:end], start, end, stop - first))
    return chunks


def chunk_key(doc_id: str, page: int, index: int) -> str:
    """`<doc_id>:p<page>:c<index>`, for example `3M_2018_10K:p59:c0` (SPEC 4)."""
    return f"{doc_id}:p{page}:c{index}"


def parse_chunk_key(key: str) -> tuple[str, int, int]:
    """(doc_id, page, index) of a chunk key; ValueError for anything else."""
    match = _KEY.fullmatch(key)
    if match is None:
        raise ValueError(f"not a chunk key: {key!r}")
    doc_id, page, index = match.groups()
    return doc_id, int(page), int(index)


def chunk_order(key: str) -> tuple[str, int, int]:
    """The sort key of chunk order: doc_id in code-point order, then page and index as
    numbers (SPEC 4)."""
    return parse_chunk_key(key)


def form_label(doc_type: str) -> str:
    """The form of a FinanceBench or development doc_type (SPEC 4); ValueError naming any
    other value."""
    if doc_type not in FORM_LABELS:
        raise ValueError(f"doc_type {doc_type!r} is not one of {', '.join(FORM_LABELS)}")
    return FORM_LABELS[doc_type]


def header(company: str, form: str, doc_id: str, page: int) -> str:
    """`{company}, {form}, {doc_id}, page {page}` (SPEC 4)."""
    return f"{company}, {form}, {doc_id}, page {page}"


def embed_text(header: str, text: str, tokenizer, limit: int = 510) -> str:
    """`header + "\\n" + text`, the text that is embedded and indexed (SPEC 4).

    It raises ValueError when that has more than `limit` tokens without special tokens:
    nothing is truncated.
    """
    indexed = header + "\n" + text
    n_tokens = len(tokenizer.encode(indexed, add_special_tokens=False).ids)
    if n_tokens > limit:
        raise ValueError(f"the text to embed of {header} has {n_tokens} tokens, over {limit}")
    return indexed
