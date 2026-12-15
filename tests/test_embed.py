"""TESTING section 5: embeddings (SPEC 5, 23.1).

All of these need the embedding model in models/ and share one Embedder.
"""

from __future__ import annotations

import numpy as np
import pytest
from testsupport import shared_embedder

pytestmark = pytest.mark.model

INSTRUCTION = "Represent this sentence for searching relevant passages: "


@pytest.fixture
def embedder(model_dir):
    return shared_embedder(model_dir)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def test_t5_1_embed_passages_shape_and_norm(embedder):
    """T5.1: shape (3, 768), float32, unit rows (SPEC 5)."""
    vectors = embedder.embed_passages(
        [
            "Net sales increased in the year.",
            "The company repurchased shares during the quarter.",
            "Operating expenses were lower than in the prior year.",
        ]
    )
    assert vectors.shape == (3, 768)
    assert vectors.dtype == np.float32
    norms = np.linalg.norm(vectors.astype(np.float64), axis=1)
    assert np.all(np.abs(norms - 1.0) <= 1e-5)


def test_t5_2_same_text_twice_and_in_a_padded_batch(embedder):
    """T5.2: identical bits twice; cosine >= 0.99999 alone and in a batch of 32 (SPEC 5)."""
    text = "Net sales increased in the year."
    first = embedder.embed_passages([text])
    second = embedder.embed_passages([text])
    assert first.tobytes() == second.tobytes()

    longer = [
        f"Note {i}. "
        + "The company reported its results for the quarter and the year. " * (2 + i % 5)
        for i in range(31)
    ]
    assert all(len(other) > len(text) for other in longer)
    in_batch = embedder.embed_passages([text, *longer])
    assert in_batch.shape == (32, 768)
    assert _cosine(first[0], in_batch[0]) >= 0.99999


def test_t5_3_embed_query_is_the_instruction_and_the_query(embedder):
    """T5.3: embed_query("x") is the passage embedding of the instruction and "x" (SPEC 5)."""
    query = embedder.embed_query("x")
    passage = embedder.embed_passages([INSTRUCTION + "x"])[0]
    assert np.array_equal(query, passage)
    assert query.tobytes() == passage.tobytes()


def test_t5_4_onnx_runtime_session(embedder):
    """T5.4: CPU provider only; 4 intra-op threads and 1 inter-op thread (SPEC 5)."""
    assert embedder.session.get_providers() == ["CPUExecutionProvider"]
    options = embedder.session.get_session_options()
    assert options.intra_op_num_threads == 4
    assert options.inter_op_num_threads == 1


def test_t5_5_a_sanity_check_of_meaning(embedder):
    """T5.5: a query is nearer the passage about revenue than the one about weather."""
    q = embedder.embed_query("total revenue")
    on_topic, off_topic = embedder.embed_passages(
        ["Net sales increased in the year", "The weather was mild in the spring"]
    )
    assert _cosine(q, on_topic) > _cosine(q, off_topic)


def test_t5_6_a_query_over_510_tokens_raises(embedder, model_dir):
    """T5.6: a query of more than 510 tokens with its instruction raises (SPEC 5, 23.1).

    One query has 511 tokens with its instruction, not counting [CLS] and [SEP], so it is
    over 510 whether or not those two are counted; the other is far over.
    """
    from tokenizers import Tokenizer

    count = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    count.no_truncation()
    count.no_padding()

    def n_tokens(query: str) -> int:
        return len(count.encode(INSTRUCTION + query, add_special_tokens=False).ids)

    words = 1
    while n_tokens(" ".join(["a"] * words)) < 511:
        words += 1
    just_over = " ".join(["a"] * words)
    assert n_tokens(just_over) == 511
    with pytest.raises(ValueError):
        embedder.embed_query(just_over)
    with pytest.raises(ValueError):
        embedder.embed_query(" ".join(["revenue"] * 2000))
