"""Embeddings with bge-base-en-v1.5 on ONNX Runtime (SPEC 5, 23.1)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "

PROVIDER = "CPUExecutionProvider"
DIM = 768
# The model reads at most 512 tokens: 510 of text with [CLS] and [SEP] (SPEC 4, 5).
MAX_TEXT_TOKENS = 510
MAX_TOKENS = MAX_TEXT_TOKENS + 2


def load_tokenizer(model_dir: Path):
    """The model's `tokenizer.json` as a `tokenizers.Tokenizer`, truncation and padding off."""
    tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return tokenizer


class Embedder:
    """`.session`, `.tokenizer`, `.embed_passages(texts)` and `.embed_query(text)`."""

    def __init__(self, model_dir: Path, threads: int = 4, batch: int = 32) -> None:
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(
            str(model_dir / "onnx" / "model.onnx"), sess_options=options, providers=[PROVIDER]
        )
        providers = self.session.get_providers()
        if providers != [PROVIDER]:
            raise RuntimeError(f"the ONNX Runtime session lists {providers}; only {PROVIDER}")
        self.tokenizer = load_tokenizer(model_dir)
        self.batch = batch

    def _embed_batch(self, texts: list[str]) -> np.ndarray:
        """One padded batch: row 0 ([CLS]) of last_hidden_state over its L2 norm (SPEC 5)."""
        encodings = [self.tokenizer.encode(text, add_special_tokens=True) for text in texts]
        longest = max(len(encoding.ids) for encoding in encodings)
        if longest > MAX_TOKENS:
            raise ValueError(
                f"a text of {longest} tokens with [CLS] and [SEP] is longer than the"
                f" model's {MAX_TOKENS}; nothing is truncated"
            )
        input_ids = np.zeros((len(texts), longest), dtype=np.int64)  # pad id 0
        attention_mask = np.zeros((len(texts), longest), dtype=np.int64)
        for row, encoding in enumerate(encodings):
            input_ids[row, : len(encoding.ids)] = encoding.ids
            attention_mask[row, : len(encoding.ids)] = 1
        feeds = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "token_type_ids": np.zeros_like(input_ids),
        }
        (hidden,) = self.session.run(["last_hidden_state"], feeds)
        cls = np.asarray(hidden[:, 0, :], dtype=np.float32)
        return cls / np.linalg.norm(cls, axis=1, keepdims=True)

    def embed_passages(self, texts: list[str]):
        """A float32 array of n × 768 unit rows, in batches of `batch` from the first text.

        The last batch may be smaller; each batch is padded to its longest text (SPEC 5).
        """
        texts = list(texts)
        if not texts:
            return np.zeros((0, DIM), dtype=np.float32)
        batches = [
            self._embed_batch(texts[start : start + self.batch])
            for start in range(0, len(texts), self.batch)
        ]
        return np.concatenate(batches).astype(np.float32, copy=False)

    def embed_query(self, text: str):
        """The 768 values of QUERY_INSTRUCTION + `text`, embedded as a passage (SPEC 5).

        Raises ValueError when the two have more than 510 tokens without special tokens.
        """
        full = QUERY_INSTRUCTION + text
        n = len(self.tokenizer.encode(full, add_special_tokens=False).ids)
        if n > MAX_TEXT_TOKENS:
            raise ValueError(
                f"the query with its instruction has {n} tokens; at most {MAX_TEXT_TOKENS}"
                " fit the model: shorten the query"
            )
        return self.embed_passages([full])[0]
