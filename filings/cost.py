"""Costs (SPEC 1, 12.6, 23.1).

The Claude prices are those of `[prices]` in `config/eval.toml` (SPEC 23.3), which holds the
values of SPEC 1. The file read is the one beside the `filings` package that runs, whatever
the working folder, as for `pyproject.toml` in SPEC 16.
"""

from __future__ import annotations

import functools
from pathlib import Path

import filings
from filings.config import load_eval

PER_MILLION = 1_000_000
# The five token kinds of a request, as `[prices.<model>]` names their prices (SPEC 1).
TOKEN_KINDS = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")


@functools.cache
def _prices() -> dict:
    """`[prices]` of the config/eval.toml beside the package, read once."""
    path = Path(filings.__file__).parent.parent / "config" / "eval.toml"
    return load_eval(path)["prices"]


def rate_card(model: str, prompt_tokens: int) -> dict[str, float]:
    """The price per million tokens of each token kind, for a prompt of `prompt_tokens`
    (SPEC 1). A model with `long_prompt_above`, Haiku, takes its higher card when the prompt
    has more tokens than that; a prompt's tokens are its input, cache-read and cache-write
    tokens together. A model without prices raises KeyError, naming it."""
    table = _prices().get(model)
    if not isinstance(table, dict):
        raise KeyError(f"no prices for the model {model!r} in [prices] of config/eval.toml")
    above = table.get("long_prompt_above")
    prefix = "long_" if above is not None and prompt_tokens > above else ""
    return {kind: float(table[prefix + kind]) for kind in TOKEN_KINDS}


def batch_factor() -> float:
    """The share of the list price that the Message Batches API charges (SPEC 1)."""
    return float(_prices()["batch_factor"])


def claude_request_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_write_5m: int = 0,
    cache_write_1h: int = 0,
    cache_read: int = 0,
    batch: bool = False,
) -> float:
    """The cost of one attempt from the usage it reported, at the prices of `model`, the
    model the request named (SPEC 12.6); with `batch`, at the batch price (SPEC 1)."""
    tokens = {
        "input": input_tokens,
        "output": output_tokens,
        "cache_read": cache_read,
        "cache_write_5m": cache_write_5m,
        "cache_write_1h": cache_write_1h,
    }
    prompt_tokens = input_tokens + cache_read + cache_write_5m + cache_write_1h
    card = rate_card(model, prompt_tokens)
    usd = sum(tokens[kind] * card[kind] for kind in TOKEN_KINDS) / PER_MILLION
    return usd * batch_factor() if batch else usd


def per_1000(costs: list[float]) -> float:
    """The mean of `costs` × 1,000 (SPEC 12.6). The Batch API line is `0.5 * per_1000(costs)`
    of the same list-price costs."""
    if not costs:
        raise ValueError("per_1000 needs the cost of at least one request")
    return sum(costs) / len(costs) * 1000


def gpu_per_1000(wall_seconds: float, n_questions: int, usd_per_hour: float = 0.8048) -> float:
    """The wall-clock hours of a run × the hourly price ÷ the questions × 1,000 (SPEC 12.6)."""
    if n_questions < 1:
        raise ValueError(f"gpu_per_1000 needs at least one question, not {n_questions}")
    return wall_seconds / 3600 * usd_per_hour / n_questions * 1000
