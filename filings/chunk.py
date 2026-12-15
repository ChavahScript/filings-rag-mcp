"""Chunks (SPEC 4, 23.1)."""

from __future__ import annotations

from dataclasses import dataclass


def window_bounds(n_tokens: int, size: int = 384, stride: int = 320) -> list[tuple[int, int]]:
    raise NotImplementedError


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
        raise NotImplementedError


def chunk_page(
    doc_id: str, page: int, text: str, tokenizer, size: int = 384, stride: int = 320
) -> list[Chunk]:
    raise NotImplementedError


def chunk_key(doc_id: str, page: int, index: int) -> str:
    raise NotImplementedError


def parse_chunk_key(key: str) -> tuple[str, int, int]:
    raise NotImplementedError


def chunk_order(key: str) -> tuple[str, int, int]:
    raise NotImplementedError


def form_label(doc_type: str) -> str:
    raise NotImplementedError


def header(company: str, form: str, doc_id: str, page: int) -> str:
    raise NotImplementedError


def embed_text(header: str, text: str, tokenizer, limit: int = 510) -> str:
    raise NotImplementedError
