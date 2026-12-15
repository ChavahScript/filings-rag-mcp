"""Embeddings with bge-base-en-v1.5 on ONNX Runtime (SPEC 5, 23.1)."""

from __future__ import annotations

from pathlib import Path

QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


def load_tokenizer(model_dir: Path):
    raise NotImplementedError


class Embedder:
    """`.session`, `.tokenizer`, `.embed_passages(texts)` and `.embed_query(text)`."""

    def __init__(self, model_dir: Path, threads: int = 4, batch: int = 32) -> None:
        raise NotImplementedError

    def embed_passages(self, texts: list[str]):
        raise NotImplementedError

    def embed_query(self, text: str):
        raise NotImplementedError
